"""RFC 9562 UUIDv7 generator and validator utilities.

UUIDv7 embeds a 48-bit Unix epoch millisecond timestamp followed by version bits (0111),
12 bits of randomness, variant bits (10), and 62 bits of randomness, producing
time-ordered, globally unique 36-character UUID strings.
"""

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    """Generate a standard RFC 9562 UUIDv7 object."""
    nanoseconds = time.time_ns()
    timestamp_ms = nanoseconds // 1_000_000

    # 10 random bytes (80 bits)
    rand_bytes = os.urandom(10)
    rand_a = int.from_bytes(rand_bytes[:2], "big") & 0x0FFF  # 12 bits
    rand_b = int.from_bytes(rand_bytes[2:], "big") & ((1 << 62) - 1)  # 62 bits

    uuid_int = (timestamp_ms & 0xFFFFFFFFFFFF) << 80
    uuid_int |= 0x7 << 76  # version 7
    uuid_int |= rand_a << 64
    uuid_int |= 0x2 << 62  # RFC 9562 variant (10xx)
    uuid_int |= rand_b

    return uuid.UUID(int=uuid_int)


def uuid7_str() -> str:
    """Generate a standard RFC 9562 UUIDv7 string."""
    return str(uuid7())


def is_valid_uuid(val: str) -> bool:
    """Return True if val is a valid UUID string."""
    if not val or not isinstance(val, str):
        return False
    try:
        uuid.UUID(val.strip())
        return True
    except (ValueError, AttributeError):
        return False
