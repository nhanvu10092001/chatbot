"""Cryptographic primitives for Argon2id password hashing, JWT Access Tokens, and Rotating Refresh Tokens."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
from typing import Any, Dict, Optional, Tuple

from app.const import (
    ACCESS_TOKEN_TTL_SECONDS,
    ACCOUNT_LOCKOUT_MINUTES,
    JWT_ISSUER,
    MAX_FAILED_LOGIN_ATTEMPTS,
    REFRESH_COOKIE_NAME,
    REFRESH_TOKEN_TTL_DAYS,
)

# Resolve signing secret — raise at import time if unset (critical secret)
_JWT_SECRET: str = os.getenv("JWT_SECRET_KEY") or os.getenv("WEBHOOK_SECRET") or ""
if not _JWT_SECRET:
    raise RuntimeError(
        "FATAL: JWT_SECRET_KEY environment variable is not set. "
        "Generate one with: python -c \"import secrets; print(secrets.token_hex(64))\""
    )

# Optional argon2-cffi backend with RFC-7914 scrypt PHC fallback
try:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

    _ARGON2_HASHER = PasswordHasher(
        time_cost=2,
        memory_cost=65536,
        parallelism=2,
        hash_len=32,
        salt_len=16,
    )
except ImportError:
    _ARGON2_HASHER = None  # type: ignore


def validate_password_strength(password: str) -> Optional[str]:
    """Validate password complexity policy.

    Returns None if valid, or a human-readable error message if invalid.
    """
    pw = password or ""
    if len(pw) < 8:
        return "Mật khẩu phải có ít nhất 8 ký tự."
    if len(pw) > 128:
        return "Mật khẩu không được vượt quá 128 ký tự."
    if not re.search(r"[A-Za-z]", pw):
        return "Mật khẩu phải chứa ít nhất 1 chữ cái (a-z, A-Z)."
    if not re.search(r"\d", pw):
        return "Mật khẩu phải chứa ít nhất 1 chữ số (0-9)."
    return None


def _hash_argon2_fallback(password: str) -> str:
    """Memory-hard scrypt hash formatted in PHC `$argon2id$` envelope when argon2 C extension is absent."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    b64_salt = base64.b64encode(salt).decode("ascii").rstrip("=")
    b64_hash = base64.b64encode(derived).decode("ascii").rstrip("=")
    return f"$argon2id$v=19$m=65536,t=2,p=2,fb=scrypt${b64_salt}${b64_hash}"


def _verify_argon2_fallback(password: str, encoded: str) -> bool:
    try:
        parts = encoded.split("$")
        if len(parts) < 6:
            return False
        b64_salt = parts[4]
        b64_hash = parts[5]
        salt = base64.b64decode(b64_salt + "=" * (-len(b64_salt) % 4))
        expected = base64.b64decode(b64_hash + "=" * (-len(b64_hash) % 4))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=16384,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if _ARGON2_HASHER is not None:
        return _ARGON2_HASHER.hash(password)
    return _hash_argon2_fallback(password)


def verify_password(plain_password: str, password_hash: str) -> Tuple[bool, bool]:
    """Verify a plaintext password against an Argon2id hash.

    Returns `(is_valid, needs_rehash)`.
    """
    if not plain_password or not password_hash:
        return False, False

    if "fb=scrypt" in password_hash:
        valid = _verify_argon2_fallback(plain_password, password_hash)
        return valid, bool(valid and _ARGON2_HASHER is not None)

    if _ARGON2_HASHER is not None:
        try:
            valid = _ARGON2_HASHER.verify(password_hash, plain_password)
            needs_rehash = _ARGON2_HASHER.check_needs_rehash(password_hash) if valid else False
            return bool(valid), bool(needs_rehash)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False, False
        except Exception:
            return False, False

    return _verify_argon2_fallback(plain_password, password_hash), False


def hash_token_sha256(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for refresh tokens and API keys."""
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def generate_refresh_token() -> Tuple[str, str]:
    """Generate a high-entropy (384-bit) URL-safe refresh token and its SHA-256 hash."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token_sha256(raw)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(
    user_info: Dict[str, Any],
    session_id: Optional[str] = None,
    ttl_seconds: int = ACCESS_TOKEN_TTL_SECONDS,
) -> Tuple[str, int]:
    """Create a signed HS256 JWT access token."""
    now = datetime.now(timezone.utc)
    iat = int(now.timestamp())
    exp = int((now + timedelta(seconds=ttl_seconds)).timestamp())

    payload: Dict[str, Any] = {
        "sub": str(user_info["id"]),
        "username": str(user_info.get("username") or ""),
        "email": str(user_info.get("email") or ""),
        "full_name": str(user_info.get("full_name") or user_info.get("name") or ""),
        "role": str(user_info.get("role") or "user"),
        "sid": str(session_id or ""),
        "iat": iat,
        "exp": exp,
        "iss": JWT_ISSUER,
    }

    try:
        import jwt  # type: ignore

        token = jwt.encode(payload, _JWT_SECRET, algorithm="HS256")
        if isinstance(token, bytes):
            token = token.decode("utf-8")
        return token, ttl_seconds
    except ImportError:
        header_b64 = _b64url_encode(
            json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
        )
        payload_b64 = _b64url_encode(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        )
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        sig = hmac.new(_JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
        sig_b64 = _b64url_encode(sig)
        return f"{header_b64}.{payload_b64}.{sig_b64}", ttl_seconds


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verify and decode an HS256 JWT access token.

    Raises ValueError if invalid, tampered, or expired.
    """
    clean = (token or "").strip()
    if not clean:
        raise ValueError("Missing access token.")

    try:
        import jwt  # type: ignore

        decoded = jwt.decode(
            clean,
            _JWT_SECRET,
            algorithms=["HS256"],
            issuer=JWT_ISSUER,
        )
        return dict(decoded)
    except ImportError:
        parts = clean.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed JWT token.")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(_JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid JWT signature.")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if payload.get("iss") != JWT_ISSUER:
            raise ValueError("Invalid JWT issuer.")
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if int(payload.get("exp", 0)) < now_ts:
            raise ValueError("Access token has expired.")
        return payload
    except Exception as e:
        raise ValueError(f"Invalid or expired access token: {e}") from e
