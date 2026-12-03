"""JWT creation/validation and bcrypt password hashing for SkillBridge."""
from datetime import datetime, timedelta, timezone
import hashlib

import bcrypt
from jose import JWTError, jwt

from .config import settings


def _normalize_password_bytes(password: str) -> bytes:
    """
    Pre-hash password with SHA-256 before passing to bcrypt.
    This eliminates bcrypt's 72-byte truncation limitation and ensures
    passwords of any length are hashed securely without collision or truncation.
    """
    return hashlib.sha256(password.encode("utf-8")).digest()


def hash_password(password: str) -> str:
    pwd_digest = _normalize_password_bytes(password)
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_digest, salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        pwd_digest = _normalize_password_bytes(plain)
        return bcrypt.checkpw(pwd_digest, hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: str) -> str:
    """Return a signed JWT valid for jwt_expire_minutes (default 24 h)."""
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode(
        {"sub": user_id, "type": "access", "iat": now, "exp": expire},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> str | None:
    """Return the user_id from a valid, unexpired token — or None if invalid."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        token_type = payload.get("type")
        if token_type is not None and token_type != "access":
            return None
        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject:
            return None
        return subject
    except JWTError:
        return None
