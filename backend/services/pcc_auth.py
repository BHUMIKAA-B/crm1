"""Isolated authentication & security service for Personal & Business Command Centre."""
from __future__ import annotations

import logging
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

import db
from models import new_id, now_iso

log = logging.getLogger("visitsarva.pcc_auth")

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
pcc_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/pcc/auth/login", auto_error=False)

# Sliding-window login rate limiter: key -> list of failed timestamps
_FAILED_ATTEMPTS: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT_MAX_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 900  # 15 minutes


def _pcc_secret() -> str:
    secret = os.environ.get("PCC_JWT_SECRET", "").strip()
    if secret:
        return secret
    base = os.environ.get("JWT_SECRET", "").strip()
    if base:
        return f"{base}::pcc_isolated"
    return "pcc_dev_isolated_secret_change_in_prod"


def hash_pcc_password(plain: str) -> str:
    return _pwd.hash(plain)


def verify_pcc_password(plain: str, hashed: str) -> bool:
    try:
        return _pwd.verify(plain, hashed)
    except Exception:
        return False


def create_pcc_token(user_id: str, email: str) -> str:
    minutes = int(os.environ.get("PCC_TOKEN_TTL_MINUTES", "720"))
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload = {
        "sub": user_id,
        "email": email,
        "scope": "pcc",
        "type": "pcc_access",
        "exp": exp,
    }
    return jwt.encode(payload, _pcc_secret(), algorithm="HS256")


def check_rate_limit(key: str) -> None:
    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    attempts = [t for t in _FAILED_ATTEMPTS[key] if t > cutoff]
    _FAILED_ATTEMPTS[key] = attempts
    if len(attempts) >= RATE_LIMIT_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again in 15 minutes.",
        )


def record_failed_attempt(key: str) -> None:
    _FAILED_ATTEMPTS[key].append(time.time())


def clear_failed_attempts(key: str) -> None:
    _FAILED_ATTEMPTS.pop(key, None)


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def ensure_pcc_owner() -> None:
    """Create the initial PCC owner account from environment variables if none exists."""
    email = os.environ.get("PCC_OWNER_EMAIL", "").strip().lower()
    password = os.environ.get("PCC_OWNER_PASSWORD", "").strip()
    name = os.environ.get("PCC_OWNER_NAME", "Command Centre Owner").strip() or "Command Centre Owner"

    if not email or not password:
        log.info("PCC_OWNER_EMAIL / PCC_OWNER_PASSWORD not set — skipping PCC owner seed.")
        return

    existing = await db.pcc_users().find_one({"email": email}, {"_id": 0, "id": 1})
    if existing:
        return

    owner_count = await db.pcc_users().count_documents({})
    if owner_count > 0:
        return

    doc = {
        "id": new_id(),
        "email": email,
        "name": name,
        "password_hash": hash_pcc_password(password),
        "role": "pcc_owner",
        "is_active": True,
        "settings": {
            "theme": "dark",
            "currency": "INR",
            "daily_review_hour": 21,
            "browser_notifications": True,
        },
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.pcc_users().insert_one(doc)
    log.info("Initialized private PCC owner account for %s", email)


async def get_current_pcc_owner(
    token: Optional[str] = Depends(pcc_oauth2_scheme),
) -> dict:
    """Strictly authenticate PCC owner using isolated PCC JWT & pcc_users collection."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Command Centre authentication required.",
        )
    try:
        payload = jwt.decode(token, _pcc_secret(), algorithms=["HS256"])
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Command Centre session.",
        )

    if payload.get("scope") != "pcc" or payload.get("type") != "pcc_access":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid token scope for Command Centre.",
        )

    uid = payload.get("sub")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")

    user = await db.pcc_users().find_one({"id": uid, "is_active": True}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Command Centre owner account not found or inactive.",
        )
    return user
