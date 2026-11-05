"""Authentication, Argon2id password hashing, JWT Access Token, and Rotating Refresh Token engine."""

from app.auth.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    REFRESH_COOKIE_NAME,
    REFRESH_TOKEN_TTL_DAYS,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_token_sha256,
    validate_password_strength,
    verify_password,
)
from app.auth.dependencies import (
    get_current_user,
    get_optional_user,
    require_admin,
)

__all__ = [
    "ACCESS_TOKEN_TTL_SECONDS",
    "REFRESH_COOKIE_NAME",
    "REFRESH_TOKEN_TTL_DAYS",
    "create_access_token",
    "decode_access_token",
    "generate_refresh_token",
    "hash_password",
    "hash_token_sha256",
    "validate_password_strength",
    "verify_password",
    "get_current_user",
    "get_optional_user",
    "require_admin",
]
