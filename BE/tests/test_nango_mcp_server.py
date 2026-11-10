"""Unit and Contract tests for the Dedicated Nango Personal Tools MCP Server (`nango-mcp`).

Verifies:
- Health check endpoint (`GET /`)
- Tool list discovery (`GET /mcp/tools/list` and `POST /mcp/tools/list`)
- MCP JSON-RPC 2.0 protocol compliance
- Zero-Leakage isolation enforcement (rejecting calls without `user_id` in `_meta.configurable`)
- Tool execution error handling and unknown tool rejection
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Add nango-mcp directory to sys.path so we can import its FastAPI app
nango_mcp_dir = Path(__file__).resolve().parent.parent.parent / "nango-mcp"
if str(nango_mcp_dir) not in sys.path:
    sys.path.insert(0, str(nango_mcp_dir))

from main import app as nango_app  # noqa: E402


@pytest.fixture
def client():
    """Create a FastAPI TestClient for nango-mcp."""
    return TestClient(nango_app)


def test_health_check(client):
    """Test the root health check endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "nango-mcp-server"
    assert data["tools_count"] >= 5
    assert "gmail_search_emails" in data["tools"]
    assert "google_calendar_list_events" in data["tools"]


def test_list_tools(client):
    """Test listing tools via GET and POST /mcp/tools/list."""
    for method in ["get", "post"]:
        res = getattr(client, method)("/mcp/tools/list")
        assert res.status_code == 200
        data = res.json()
        assert "tools" in data
        tool_names = [t["name"] for t in data["tools"]]
        assert "gmail_search_emails" in tool_names
        assert "gmail_send_email" in tool_names
        assert "google_calendar_list_events" in tool_names
        assert "google_calendar_create_event" in tool_names
        assert "outlook_search_emails" in tool_names


def test_call_tool_missing_user_id_rejected_zero_leakage(client):
    """Zero-Leakage verification: Tool call without user_id MUST be rejected with error code -32001."""
    payload = {
        "jsonrpc": "2.0",
        "id": "req-123",
        "params": {
            "name": "gmail_search_emails",
            "arguments": {"query": "test"},
            "_meta": {
                "configurable": {}  # No user_id
            },
        },
    }
    res = client.post("/mcp/tools/call", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["jsonrpc"] == "2.0"
    assert data["id"] == "req-123"
    assert "error" in data
    assert data["error"]["code"] == -32001
    assert "Zero-Leakage Violation" in data["error"]["message"]


def test_call_unknown_tool(client):
    """Tool call with an unknown tool name returns JSON-RPC -32601."""
    payload = {
        "jsonrpc": "2.0",
        "id": "req-456",
        "params": {
            "name": "non_existent_tool",
            "arguments": {},
            "_meta": {
                "configurable": {"user_id": "test_user_1"}
            },
        },
    }
    res = client.post("/mcp/tools/call", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["jsonrpc"] == "2.0"
    assert data["error"]["code"] == -32601
    assert "not found" in data["error"]["message"]


@patch("httpx.AsyncClient.get")
def test_call_gmail_search_success(mock_get, client):
    """Test calling gmail_search_emails with user_id forwards to Nango proxy and returns JSON-RPC result."""
    def mock_get_impl(url, *args, **kwargs):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        if "messages/msg1" in url:
            mock_resp.json.return_value = {
                "id": "msg1",
                "snippet": "Test email content snippet",
                "payload": {"headers": [{"name": "Subject", "value": "Meeting tomorrow"}]},
            }
        else:
            mock_resp.json.return_value = {"messages": [{"id": "msg1"}]}
        return mock_resp

    mock_get.side_effect = mock_get_impl

    payload = {
        "jsonrpc": "2.0",
        "id": "req-789",
        "params": {
            "name": "gmail_search_emails",
            "arguments": {"query": "is:unread", "max_results": 2},
            "_meta": {
                "configurable": {"user_id": "user_xyz"}
            },
        },
    }
    res = client.post("/mcp/tools/call", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["jsonrpc"] == "2.0"
    assert data["id"] == "req-789"
    assert "result" in data
    assert data["result"]["isError"] is False
    assert len(data["result"]["content"]) > 0
    assert "Meeting tomorrow" in data["result"]["content"][0]["text"]
    assert "Test email content snippet" in data["result"]["content"][0]["text"]
