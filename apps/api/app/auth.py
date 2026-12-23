from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import time
from typing import Any, Callable, Dict

from fastapi import Depends, HTTPException, Request

from app.config import settings

PBKDF2_ROUNDS = 10_000
JWT_TTL_SECONDS = 12 * 3600

ROLE_RANK: Dict[str, int] = {
    "INTERVIEWER": 1,
    "RECRUITER": 2,
    "HIRING_MANAGER": 3,
}


def normalize_role(role: str) -> str:
    upper = (role or "").strip().upper()
    if upper not in ROLE_RANK:
        raise ValueError(f"Unknown role: {role}")
    return upper


def role_has_at_least(role: str, min_role: str) -> bool:
    r = ROLE_RANK.get((role or "").strip().upper(), 0)
    m = ROLE_RANK.get((min_role or "").strip().upper(), 99)
    return r >= m


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    parts = (stored_hash or "").split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        rounds = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(actual, expected)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def sign_jwt(
    *,
    user_id: int,
    email: str,
    full_name: str,
    role: str,
    secret: str | None = None,
    ttl_seconds: int = JWT_TTL_SECONDS,
) -> str:
    key = (secret or settings.JWT_SECRET).encode("utf-8")
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload_obj = {
        "sub": str(user_id),
        "email": email,
        "full_name": full_name,
        "role": normalize_role(role),
        "exp": int(time.time()) + int(ttl_seconds),
    }
    payload = _b64url_encode(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(key, signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_jwt(token: str, secret: str | None = None) -> Dict[str, Any]:
    parts = (token or "").split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT")
    key = (secret or settings.JWT_SECRET).encode("utf-8")
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    expected_sig = hmac.new(key, signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(parts[2])
    except Exception as exc:
        raise ValueError("Invalid JWT signature encoding") from exc
    if not hmac.compare_digest(actual_sig, expected_sig):
        raise ValueError("Invalid JWT signature")
    try:
        claims = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Invalid JWT payload") from exc
    if int(claims.get("exp", 0)) <= int(time.time()):
        raise ValueError("JWT token expired")
    if claims.get("role") not in ROLE_RANK:
        raise ValueError("Invalid role claim")
    return claims


@dataclass(frozen=True)
class AuthUser:
    id: int
    email: str
    full_name: str
    role: str

    def has_at_least(self, min_role: str) -> bool:
        return role_has_at_least(self.role, min_role)


def _extract_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization") or ""
    if auth_header.startswith("Bearer "):
        tok = auth_header[7:].strip()
        if tok:
            return tok
    q_tok = (request.query_params.get("token") or "").strip()
    return q_tok or None


def get_current_user(request: Request) -> AuthUser:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Missing authentication token")
    try:
        claims = verify_jwt(token)
        return AuthUser(
            id=int(claims["sub"]),
            email=str(claims["email"]),
            full_name=str(claims["full_name"]),
            role=str(claims["role"]),
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def require_role(min_role: str) -> Callable[[AuthUser], AuthUser]:
    def _checker(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if not user.has_at_least(min_role):
            raise HTTPException(
                status_code=403,
                detail=f"Role {user.role} lacks permission; requires {min_role} or higher",
            )
        return user

    return _checker
