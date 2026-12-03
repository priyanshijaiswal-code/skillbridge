import hashlib
import secrets
from pathlib import Path

from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, Security, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import RedirectResponse
from sqlalchemy import delete as sqla_delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import create_access_token, decode_access_token, hash_password, verify_password
from .config import settings
from .database import Analysis, User, get_session
from .groq_service import GapAnalysisError, RateLimitError, analyze_with_groq
from .locks import user_analysis_lock
from .models import (
    AnalyzeRequestMetadata,
    AnalyzeResponse,
    DeleteResponse,
    GapAnalysisResult,
    HistoryItem,
    HistoryResponse,
    LoginRequest,
    MetricsResponse,
    RegisterRequest,
    ScoreDistribution,
    SkillCount,
    TokenResponse,
    UserResponse,
)
from .pdf_service import extract_resume_text

app = FastAPI(title="SkillBridge", version="1.0.0")
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.effective_session_secret_key,
    https_only=settings.session_cookie_secure,
    same_site="lax",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_DUMMY_PASSWORD_HASH = hash_password("skillbridge-timing-guard-placeholder")
_UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MB


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an uploaded file in chunks and reject payloads exceeding max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Resume must be a non-empty PDF no larger than 10 MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@app.get("/health")
async def health() -> dict[str, str]:
    """Lightweight liveness check for load balancers and local verification."""
    return {"status": "ok"}

_bearer = HTTPBearer(auto_error=False)
oauth = OAuth()
if settings.google_client_id and settings.google_client_secret:
    oauth.register(
        name="google",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


def set_session_cookie(response: Response, user_id: str) -> None:
    response.set_cookie(
        key="skillbridge_session",
        value=create_access_token(user_id),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Validate Bearer JWT and return the authenticated User object."""
    token = credentials.credentials if credentials else request.cookies.get("skillbridge_session")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header. Please sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = decode_access_token(token)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = (await session.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


# ── Auth Endpoints ────────────────────────────────────────────────────────────

@app.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    req: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    existing = (await session.execute(select(User).where(User.user_id == req.user_id))).scalar_one_or_none()
    if existing and not existing.legacy_claimable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this ID/username already exists.",
        )
    hashed = await run_in_threadpool(hash_password, req.password)
    if existing:
        # The pre-auth version stored analyses by user ID only. A matching
        # legacy record can be claimed exactly once by setting its password.
        existing.password_hash = hashed
        existing.legacy_claimable = False
        user = existing
    else:
        user = User(user_id=req.user_id, password_hash=hashed)
        session.add(user)
    await session.commit()

    set_session_cookie(response, user.user_id)
    return TokenResponse(user_id=user.user_id)


@app.post("/auth/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    user = (await session.execute(select(User).where(User.user_id == req.user_id))).scalar_one_or_none()
    candidate_hash = user.password_hash if user else _DUMMY_PASSWORD_HASH
    password_valid = await run_in_threadpool(verify_password, req.password, candidate_hash)
    if not user or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    set_session_cookie(response, user.user_id)
    return TokenResponse(user_id=user.user_id)


@app.get("/auth/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(user_id=current_user.user_id, created_at=current_user.created_at)


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response) -> None:
    response.delete_cookie("skillbridge_session", path="/")


@app.get("/auth/google/login")
async def google_login(request: Request):
    client = oauth.create_client("google")
    if client is None:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured.")
    redirect_uri = request.url_for("google_callback")
    return await client.authorize_redirect(request, redirect_uri, nonce=secrets.token_urlsafe(24))


@app.get("/auth/google/callback", name="google_callback")
async def google_callback(request: Request, session: AsyncSession = Depends(get_session)) -> RedirectResponse:
    client = oauth.create_client("google")
    if client is None:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured.")
    try:
        token = await client.authorize_access_token(request)
    except OAuthError as exc:
        raise HTTPException(status_code=401, detail="Google sign-in could not be completed.") from exc
    userinfo = token.get("userinfo")
    if not userinfo or not userinfo.get("sub"):
        raise HTTPException(status_code=401, detail="Google did not return a valid user identity.")
    subject = str(userinfo["sub"])
    user = (await session.execute(select(User).where(User.google_subject == subject))).scalar_one_or_none()
    if user is None:
        opaque_user_id = "google_" + hashlib.sha256(subject.encode()).hexdigest()[:24]
        user = User(user_id=opaque_user_id, password_hash="oauth_only", google_subject=subject)
        session.add(user)
        await session.commit()
    response = RedirectResponse(url=f"{settings.frontend_url}?google=success", status_code=status.HTTP_303_SEE_OTHER)
    set_session_cookie(response, user.user_id)
    return response


# ── In-memory burst & concurrency protection tracking ─────────────────────────
# ── Analysis Endpoints ────────────────────────────────────────────────────────

@app.post("/analyze", response_model=AnalyzeResponse, status_code=status.HTTP_201_CREATED)
async def analyze_resume(
    job_description: str = Form(...),
    resume: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AnalyzeResponse:
    """Analyze resume with Groq. Requires authenticated user with concurrency & quota checks."""
    user_id = current_user.user_id

    try:
        validated_meta = AnalyzeRequestMetadata(job_description=job_description)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        ) from exc
    job_description = validated_meta.job_description

    if resume.content_type != "application/pdf":
        raise HTTPException(status_code=415, detail="resume must be a PDF (application/pdf).")
    pdf_bytes = await _read_upload_limited(resume, settings.max_resume_bytes)
    if not pdf_bytes:
        raise HTTPException(status_code=413, detail="Resume must be a non-empty PDF no larger than 10 MB.")

    async with user_analysis_lock(user_id) as lock_acquired:
        if not lock_acquired:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="An analysis is already in progress for your account. Please wait for it to finish.",
            )

        hourly_count: int = (await session.execute(
            text("SELECT COUNT(*) FROM analyses WHERE user_id = :uid AND created_at >= NOW() - INTERVAL '1 hour'"),
            {"uid": user_id},
        )).scalar() or 0
        if hourly_count >= settings.max_analyses_per_hour:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Hourly analysis quota exceeded ({hourly_count}/{settings.max_analyses_per_hour} per hour). "
                    "Please wait before submitting additional analyses."
                ),
            )

        elapsed = (await session.execute(
            text("SELECT EXTRACT(EPOCH FROM NOW() - MAX(created_at)) FROM analyses WHERE user_id = :uid"),
            {"uid": user_id},
        )).scalar()
        if elapsed is not None and float(elapsed) < settings.min_seconds_between_analyses:
            wait_seconds = max(1, int(settings.min_seconds_between_analyses - float(elapsed)) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Please wait {wait_seconds}s before submitting another analysis.",
            )

        resume_text = await run_in_threadpool(extract_resume_text, pdf_bytes)
        try:
            result = await analyze_with_groq(resume_text, job_description)
        except RateLimitError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc
        except GapAnalysisError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        record = Analysis(
            user_id=user_id,
            resume_filename=resume.filename or "resume.pdf",
            resume_content_type=resume.content_type,
            resume_size_bytes=len(pdf_bytes),
            resume_text=resume_text if settings.store_resume_text else "",
            job_description=job_description,
            result_json=result.model_dump(),
        )
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return AnalyzeResponse(analysis_id=record.id, resume_filename=record.resume_filename, result=result)



@app.get("/history", response_model=HistoryResponse)
async def get_my_history(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> HistoryResponse:
    """Return analyses for the currently authenticated user."""
    rows = (await session.execute(
        select(Analysis).where(Analysis.user_id == current_user.user_id).order_by(Analysis.created_at.desc())
    )).scalars().all()
    return HistoryResponse(
        user_id=current_user.user_id,
        analyses=[HistoryItem(
            analysis_id=row.id,
            resume_filename=row.resume_filename,
            job_description=row.job_description,
            result=GapAnalysisResult.model_validate(row.result_json),
            created_at=row.created_at,
        ) for row in rows],
    )


@app.get("/history/{user_id}", response_model=HistoryResponse)
async def get_history(
    user_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> HistoryResponse:
    """Scoped strictly to current authenticated user."""
    if current_user.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You can only view your own history.",
        )
    rows = (await session.execute(
        select(Analysis).where(Analysis.user_id == user_id).order_by(Analysis.created_at.desc())
    )).scalars().all()
    return HistoryResponse(
        user_id=user_id,
        analyses=[HistoryItem(
            analysis_id=row.id,
            resume_filename=row.resume_filename,
            job_description=row.job_description,
            result=GapAnalysisResult.model_validate(row.result_json),
            created_at=row.created_at,
        ) for row in rows],
    )


@app.delete("/history/{user_id}", response_model=DeleteResponse)
async def delete_history(
    user_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DeleteResponse:
    """Enforce data deletion for user's own data."""
    if current_user.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. You can only delete your own history.",
        )
    result = await session.execute(
        sqla_delete(Analysis).where(Analysis.user_id == user_id)
    )
    await session.commit()
    count: int = result.rowcount
    return DeleteResponse(
        user_id=user_id,
        deleted_count=count,
        message=f"Deleted {count} analysis record(s) for user '{user_id}'.",
    )


@app.get("/metrics", response_model=MetricsResponse)
async def get_metrics(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MetricsResponse:
    """Return evaluation metrics strictly scoped to the authenticated user."""
    user_filter = "user_id = :uid"
    params: dict = {"uid": current_user.user_id}

    def where(*extra_conditions: str) -> str:
        conds = [user_filter] + list(extra_conditions)
        return "WHERE " + " AND ".join(conds)

    total: int = (await session.execute(
        text(f"SELECT COUNT(*) FROM analyses {where()}"), params
    )).scalar() or 0

    avg_raw = (await session.execute(
        text(f"SELECT AVG((result_json->>'overall_match_score')::int) FROM analyses {where()}"), params
    )).scalar()
    avg_score: float = round(float(avg_raw), 1) if avg_raw is not None else 0.0

    dist = (await session.execute(text(f"""
        SELECT
          COUNT(*) FILTER (WHERE (result_json->>'overall_match_score')::int <  25) AS low,
          COUNT(*) FILTER (WHERE (result_json->>'overall_match_score')::int BETWEEN 25 AND 49) AS fair,
          COUNT(*) FILTER (WHERE (result_json->>'overall_match_score')::int BETWEEN 50 AND 74) AS good,
          COUNT(*) FILTER (WHERE (result_json->>'overall_match_score')::int >= 75)             AS strong
        FROM analyses {where()}
    """), params)).one()

    missing_rows = (await session.execute(text(f"""
        SELECT skill, COUNT(*) AS cnt
        FROM analyses, jsonb_array_elements_text(result_json->'missing_skills') AS skill
        {where()}
        GROUP BY skill ORDER BY cnt DESC LIMIT 10
    """), params)).all()

    matched_rows = (await session.execute(text(f"""
        SELECT skill, COUNT(*) AS cnt
        FROM analyses, jsonb_array_elements_text(result_json->'matched_skills') AS skill
        {where()}
        GROUP BY skill ORDER BY cnt DESC LIMIT 10
    """), params)).all()

    recent_filter = "created_at >= NOW() - INTERVAL '7 days'"
    recent: int = (await session.execute(
        text(f"SELECT COUNT(*) FROM analyses {where(recent_filter)}"),
        params,
    )).scalar() or 0

    return MetricsResponse(
        total_analyses=total,
        avg_score=avg_score,
        recent_count=recent,
        score_distribution=ScoreDistribution(
            low=int(dist.low or 0),
            fair=int(dist.fair or 0),
            good=int(dist.good or 0),
            strong=int(dist.strong or 0),
        ),
        top_missing_skills=[SkillCount(skill=r.skill, count=int(r.cnt)) for r in missing_rows],
        top_matched_skills=[SkillCount(skill=r.skill, count=int(r.cnt)) for r in matched_rows],
    )


_FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
