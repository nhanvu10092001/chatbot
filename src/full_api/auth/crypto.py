"""
Encryption utilities for sensitive user data (e.g., API keys).
Uses Fernet symmetric encryption from the cryptography library.
"""
from cryptography.fernet import Fernet
from const import ENCRYPTION_KEY
from logs import logger


def _get_fernet() -> Fernet:
    """Get Fernet instance using ENCRYPTION_KEY from environment."""
    if not ENCRYPTION_KEY:
        raise ValueError(
            "ENCRYPTION_KEY is not set. Generate one with: "
            "python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
        )
    return Fernet(ENCRYPTION_KEY.encode() if isinstance(ENCRYPTION_KEY, str) else ENCRYPTION_KEY)


def encrypt_api_key(plain_key: str) -> str:
    """Encrypt an API key for storage in database."""
    if not plain_key:
        return ""
    try:
        f = _get_fernet()
        return f.encrypt(plain_key.encode()).decode()
    except Exception as e:
        logger.error(f"Failed to encrypt API key: {e}")
        raise


def decrypt_api_key(encrypted_key: str) -> str:
    """Decrypt an API key from database."""
    if not encrypted_key:
        return ""
    try:
        f = _get_fernet()
        return f.decrypt(encrypted_key.encode()).decode()
    except Exception as e:
        logger.error(f"Failed to decrypt API key: {e}")
        raise


def mask_api_key(plain_key: str) -> str:
    """Mask an API key for display, e.g., 'sk-proj-****abcd'."""
    if not plain_key:
        return ""
    if len(plain_key) <= 8:
        return "****"
    return plain_key[:7] + "****" + plain_key[-4:]
