from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from readquest.config import get_settings

_ALG = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(guardian_id: uuid.UUID) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(guardian_id),
        "iat": now,
        "exp": now + timedelta(minutes=s.jwt_ttl_minutes),
    }
    return jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm=_ALG)


def decode_token(token: str) -> uuid.UUID:
    """Raises jwt.PyJWTError or ValueError on an invalid token."""
    payload = jwt.decode(token, get_settings().jwt_secret.get_secret_value(), algorithms=[_ALG])
    return uuid.UUID(str(payload["sub"]))
