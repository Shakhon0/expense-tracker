"""Passwords and login tokens.

* Passwords are never stored: we keep a salted PBKDF2-SHA256 hash (Python stdlib).
* After login the client gets a JWT. It sends it back in every request as
  "Authorization: Bearer <token>", and get_current_user() checks it.
"""

import base64
import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User

TOKEN_DAYS = 30
PBKDF2_ITERATIONS = 390_000
_SECRET_FILE = Path(__file__).resolve().parents[2] / ".secret_key"  # project root, ignored by git


def _load_secret() -> str:
    """SECRET_KEY from the environment (on the server) or a local file created on first run."""
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if not _SECRET_FILE.exists():
        _SECRET_FILE.write_text(secrets.token_urlsafe(48))
    return _SECRET_FILE.read_text().strip()


SECRET_KEY = _load_secret()


# ---------- passwords ----------
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def utcnow() -> datetime:
    """Naive UTC time, the way it's stored in the database."""
    return datetime.now(UTC).replace(tzinfo=None)


# ---------- tokens ----------
def create_token(user_id: int) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(days=TOKEN_DAYS)}
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"}
    )
    if creds is None:
        raise unauthorized
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    if user is None:
        raise unauthorized
    # After a password change, tokens issued before it no longer work (e.g. on a lost phone).
    if user.password_changed_at is not None:
        changed = int(user.password_changed_at.replace(tzinfo=UTC).timestamp())
        if int(payload.get("iat", 0)) < changed:
            raise unauthorized
    return user
