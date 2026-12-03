"""Integration-style endpoint tests using FastAPI TestClient."""
from fpdf import FPDF
import pytest

from app.auth import hash_password
from app.database import User
from app.models import GapAnalysisResult, ScoreBreakdown


def _make_pdf_bytes(text: str = "Senior Python FastAPI developer with PostgreSQL and Docker.") -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.cell(0, 10, text)
    return bytes(pdf.output())


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_register_login_me_and_logout_flow(client, fake_session):
    reg = client.post("/auth/register", json={"user_id": "alice_dev", "password": "strongpassword"})
    assert reg.status_code == 201
    assert reg.json() == {"user_id": "alice_dev"}
    assert "skillbridge_session" in reg.cookies

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["user_id"] == "alice_dev"

    logout = client.post("/auth/logout")
    assert logout.status_code == 204
    assert client.get("/auth/me").status_code == 401

    client.cookies.clear()
    bad_login = client.post("/auth/login", json={"user_id": "alice_dev", "password": "wrong"})
    assert bad_login.status_code == 401

    good_login = client.post("/auth/login", json={"user_id": "alice_dev", "password": "strongpassword"})
    assert good_login.status_code == 200
    assert good_login.json() == {"user_id": "alice_dev"}

    # OAuth-only accounts cannot log in with a password
    fake_session.add(User(user_id="google_123", password_hash="oauth_only"))
    oauth_login = client.post("/auth/login", json={"user_id": "google_123", "password": "oauth_only"})
    assert oauth_login.status_code == 401


def test_analyze_validation_and_success(client, monkeypatch: pytest.MonkeyPatch):
    client.post("/auth/register", json={"user_id": "bob_dev", "password": "strongpassword"})
    pdf_bytes = _make_pdf_bytes()

    # Short job description (< 30 chars) must be rejected by backend
    short_jd = client.post(
        "/analyze",
        data={"job_description": "Too short"},
        files={"resume": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert short_jd.status_code == 422

    # Non-PDF MIME type must be rejected
    bad_mime = client.post(
        "/analyze",
        data={"job_description": "Looking for a Python FastAPI backend engineer with PostgreSQL."},
        files={"resume": ("resume.txt", b"hello", "text/plain")},
    )
    assert bad_mime.status_code == 415

    async def _fake_groq(_resume: str, _jd: str) -> GapAnalysisResult:
        return GapAnalysisResult(
            matched_skills=["Python", "FastAPI"],
            missing_skills=["Kubernetes"],
            weak_skills=[],
            overall_match_score=76,
            score_breakdown=ScoreBreakdown(
                required_skills_points=56,
                preferred_skills_points=12,
                experience_depth_points=8,
            ),
            improvement_suggestions=["Add Kubernetes deployment experience."],
        )

    monkeypatch.setattr("app.main.analyze_with_groq", _fake_groq)

    ok = client.post(
        "/analyze",
        data={"job_description": "Looking for a Python FastAPI backend engineer with PostgreSQL and Docker."},
        files={"resume": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["resume_filename"] == "resume.pdf"
    assert body["result"]["overall_match_score"] == 76

    # Tenant isolation check
    forbidden_history = client.get("/history/other_user")
    assert forbidden_history.status_code == 403

    forbidden_delete = client.delete("/history/other_user")
    assert forbidden_delete.status_code == 403

    own_delete = client.delete("/history/bob_dev")
    assert own_delete.status_code == 200
    assert own_delete.json()["deleted_count"] == 1
