"""Passwords and login tokens.

* Passwords are never stored: we keep a salted Argon2id hash (OWASP settings). Accounts created
  before it have PBKDF2 hashes; those still work and are replaced at the next login.
* After login the client gets a JWT. It sends it back in every request as
  "Authorization: Bearer <token>", and get_current_user() checks it.
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import Argon2Error, InvalidHashError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User

log = logging.getLogger("uvicorn.error")

TOKEN_DAYS = 30
MIN_SECRET = 32  # characters; HS256 needs a key at least as long as its output
_SECRET_FILE = Path(__file__).resolve().parents[2] / ".secret_key"  # project root, ignored by git


def _load_secret() -> str:
    """SECRET_KEY from the environment (on the server) or a local file created on first run."""
    if os.getenv("SECRET_KEY"):
        if len(os.environ["SECRET_KEY"]) < MIN_SECRET:
            log.warning("SECRET_KEY is too short: use at least %s random characters", MIN_SECRET)
        return os.environ["SECRET_KEY"]
    if os.getenv("RENDER"):
        log.warning("SECRET_KEY is not set: everyone is signed out after each deploy")
    if not _SECRET_FILE.exists():
        _SECRET_FILE.write_text(secrets.token_urlsafe(48))
    return _SECRET_FILE.read_text().strip()


SECRET_KEY = _load_secret()


# ---------- passwords ----------
# OWASP Password Storage Cheat Sheet: Argon2id, 19 MiB, 2 passes, 1 lane.
_argon2 = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1, type=Type.ID)
# Each check takes 19 MiB: a burst of logins must not eat the memory of a small server.
_argon2_slots = threading.BoundedSemaphore(4)


def hash_password(password: str) -> str:
    with _argon2_slots:
        return _argon2.hash(password)


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("$argon2"):
        try:
            with _argon2_slots:
                return _argon2.verify(stored, password)
        except (Argon2Error, InvalidHashError):
            return False
    try:  # pbkdf2_sha256$iterations$salt$digest — accounts created before Argon2id
        _, iterations, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def needs_rehash(stored: str) -> bool:
    """An old or weaker hash: replace it when the password is known, right after a successful login."""
    try:
        return not stored.startswith("$argon2") or _argon2.check_needs_rehash(stored)
    except InvalidHashError:
        return True


_nobody = hash_password(secrets.token_urlsafe(16))


def waste_time(password: str) -> None:
    """Check a password against nobody's hash: a login with an unknown email takes as long as a real
    one, so the response time doesn't tell which emails are registered."""
    verify_password(password, _nobody)


def utcnow() -> datetime:
    """Naive UTC time, the way it's stored in the database."""
    return datetime.now(UTC).replace(tzinfo=None)


# ---------- tokens ----------
def create_token(user_id: int, ttl: timedelta = timedelta(days=TOKEN_DAYS)) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "iat": now, "exp": now + ttl}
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
