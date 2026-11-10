"""Global pytest configuration for BE test suite."""

import os

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-test-secret-key-test-secret-key-test")
os.environ["LANGFUSE_ENABLED"] = "false"
if os.getenv("PG_HOST") == "postgres" or not os.getenv("PG_HOST"):
    os.environ["PG_HOST"] = "localhost"
if os.getenv("MINIO_ENDPOINT") == "minio:9000" or not os.getenv("MINIO_ENDPOINT"):
    os.environ["MINIO_ENDPOINT"] = "127.0.0.1:9000"
