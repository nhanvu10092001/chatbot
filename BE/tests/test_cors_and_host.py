import os
import pytest
from starlette.testclient import TestClient

from app.config import settings
from app.main import app


def test_server_host_defaults_to_all_interfaces():
    """Verify that default server host is 0.0.0.0 allowing external connections."""
    assert settings.server_host == "0.0.0.0"


def test_cors_allows_arbitrary_external_hosts():
    """Verify that preflight and simple requests from arbitrary external hosts are allowed."""
    client = TestClient(app)
    external_origin = "http://192.168.1.150:3000"

    # Preflight request
    preflight = client.options(
        "/health",
        headers={
            "Origin": external_origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == external_origin
    assert preflight.headers.get("access-control-allow-credentials") == "true"

    # Simple request
    response = client.get("/health", headers={"Origin": external_origin})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == external_origin
