"""HMAC-SHA256 webhook request signing and verification utilities."""

import hashlib
import hmac
import time
import json
from typing import Optional


# Signature validity window (seconds) — reject replays older than this
TIMESTAMP_TOLERANCE = 300  # 5 minutes


def sign_payload(payload: dict, secret: str) -> tuple[str, str]:
    """
    Create an HMAC-SHA256 signature for a webhook payload.

    Returns:
        (signature, timestamp): The hex-encoded HMAC and the Unix timestamp string.

    Signing scheme:
        message = f"{timestamp}.{canonical_json}"
        signature = HMAC-SHA256(secret, message)
    """
    timestamp = str(int(time.time()))
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    message = f"{timestamp}.{canonical}".encode("utf-8")
    signature = hmac.new(
        secret.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()
    return signature, timestamp


def verify_signature(
    payload_bytes: bytes,
    signature: str,
    timestamp: str,
    secret: str,
) -> bool:
    """
    Verify an HMAC-SHA256 signature from an incoming webhook request.

    Args:
        payload_bytes: Raw request body bytes (canonical JSON).
        signature: The X-Webhook-Signature header value.
        timestamp: The X-Webhook-Timestamp header value.
        secret: The shared HMAC secret.

    Returns:
        True if the signature is valid and within the timestamp tolerance.
    """
    # 1. Reject stale timestamps (replay protection)
    try:
        ts = int(timestamp)
    except (ValueError, TypeError):
        return False

    if abs(time.time() - ts) > TIMESTAMP_TOLERANCE:
        return False

    # 2. Reconstruct and compare signature
    # Re-serialize to canonical form to match signing side
    try:
        payload_dict = json.loads(payload_bytes)
        canonical = json.dumps(payload_dict, sort_keys=True, separators=(",", ":"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False

    message = f"{timestamp}.{canonical}".encode("utf-8")
    expected = hmac.new(
        secret.encode("utf-8"), message, hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(signature, expected)
