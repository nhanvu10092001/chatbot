"""Unit & integration tests for Sandboxed Built-in Tools (`write_todos`, `ls`, `read_file`, `write_file`, `edit_file`)
and Sandboxed Python Code Execution (`execute_python`).
"""

import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from app.agent.tools.sandbox_tools import (
    execute_python,
    execute_python_async,
    get_user_sandbox_dir,
    sandbox_edit_file,
    sandbox_ls,
    sandbox_read_file,
    sandbox_write_file,
)


@pytest.fixture(autouse=True)
def isolated_sandbox_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Redirect AGENT_SANDBOX_ROOT to a temporary test directory for every test."""
    sandbox_root = tmp_path / "agent_sandboxes"
    sandbox_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("AGENT_SANDBOX_ROOT", str(sandbox_root))
    return sandbox_root


def test_sandbox_builtin_filesystem_lifecycle():
    """Verify write_file -> ls -> read_file -> edit_file -> read_file inside the sandbox."""
    cfg = {"configurable": {"user_id": "user-alpha"}}
    state = {"messages": [], "files": {}}

    # 1. Write a file in the sandbox
    cmd = sandbox_write_file.func(
        file_path="/workspace/src/hello.py",
        content="def greet():\n    return 'Hello World'\n\nprint(greet())\n",
        state=state,
        tool_call_id="tc_1",
        config=cfg,
    )
    assert hasattr(cmd, "update")
    assert "src/hello.py" in cmd.update["files"]
    state["files"] = cmd.update["files"]

    # Verify physical file exists in the user's sandbox directory
    user_dir = get_user_sandbox_dir(config=cfg)
    assert (user_dir / "src" / "hello.py").exists()

    # 2. List files in sandbox via ls
    files_list = sandbox_ls.func(state=state, config=cfg)
    assert files_list == ["src/hello.py"]

    # 3. Read file with cat -n formatting
    read_out = sandbox_read_file.func(
        file_path="src/hello.py",
        state=state,
        offset=0,
        limit=10,
        config=cfg,
    )
    assert "def greet():" in read_out
    assert "Hello World" in read_out

    # 4. Edit file in sandbox
    edit_cmd = sandbox_edit_file.func(
        file_path="src/hello.py",
        old_string="Hello World",
        new_string="Hello Sandbox",
        state=state,
        tool_call_id="tc_2",
        replace_all=False,
        config=cfg,
    )
    assert hasattr(edit_cmd, "update")
    assert "Hello Sandbox" in edit_cmd.update["files"]["src/hello.py"]
    state["files"] = edit_cmd.update["files"]

    # Verify updated content on disk
    read_after = sandbox_read_file.func(file_path="src/hello.py", state=state, config=cfg)
    assert "Hello Sandbox" in read_after
    assert "Hello World" not in read_after


def test_sandbox_path_traversal_and_host_access_blocked():
    """Verify path traversal ('..') and host system paths ('/etc/passwd', '/Users/...') are blocked."""
    cfg = {"configurable": {"user_id": "user-sec"}}
    state = {"messages": [], "files": {}}

    for malicious_path in (
        "../../etc/passwd",
        "../secret.txt",
        "/etc/passwd",
        "/var/log/system.log",
        "/Users/si/.env",
        "subdir/../../escape.py",
    ):
        read_res = sandbox_read_file.func(file_path=malicious_path, state=state, config=cfg)
        assert "Error:" in read_res and "Sandbox security violation" in read_res

        write_res = sandbox_write_file.func(
            file_path=malicious_path,
            content="pwned",
            state=state,
            config=cfg,
        )
        assert "Error:" in write_res and "Sandbox security violation" in write_res

        edit_res = sandbox_edit_file.func(
            file_path=malicious_path,
            old_string="a",
            new_string="b",
            state=state,
            config=cfg,
        )
        assert "Error:" in edit_res and "Sandbox security violation" in edit_res


def test_multi_tenant_sandbox_isolation():
    """Verify User A's sandbox files are completely invisible to User B."""
    cfg_a = {"configurable": {"user_id": "tenant-a"}}
    cfg_b = {"configurable": {"user_id": "tenant-b"}}

    sandbox_write_file.func(
        file_path="secret_a.txt",
        content="Classified data for Tenant A",
        state={"files": {}},
        config=cfg_a,
    )

    assert sandbox_ls.func(state={"files": {}}, config=cfg_a) == ["secret_a.txt"]
    assert sandbox_ls.func(state={"files": {}}, config=cfg_b) == []

    read_b = sandbox_read_file.func(file_path="secret_a.txt", state={"files": {}}, config=cfg_b)
    assert "not found in sandbox" in read_b


@pytest.mark.asyncio
async def test_execute_python_interoperates_with_sandbox_files(monkeypatch: pytest.MonkeyPatch):
    """Verify execute_python runs in the same sandbox directory as write_file/read_file/ls and scrubs secrets."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret-host-key-12345")
    cfg = {"configurable": {"user_id": "user-python"}}
    state = {"messages": [], "files": {}}

    # 1. Agent writes a CSV file using sandbox write_file
    sandbox_write_file.func(
        file_path="scores.csv",
        content="name,score\nAlice,95\nBob,85\nCharlie,90\n",
        state=state,
        config=cfg,
    )

    # 2. Agent executes Python code that reads scores.csv and writes summary.json
    code = """
import csv, json, os

rows = []
with open("scores.csv", "r", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        rows.append(int(r["score"]))

summary = {
    "count": len(rows),
    "average": sum(rows) / len(rows),
    "leaked_key": os.environ.get("OPENAI_API_KEY"),
}
with open("summary.json", "w", encoding="utf-8") as f:
    json.dump(summary, f)

print(f"Computed average: {summary['average']}")
"""
    raw_res = await execute_python_async(code=code, file_path="compute.py", config=cfg)
    res = json.loads(raw_res)

    assert res["status"] == "success"
    assert res["exit_code"] == 0
    assert "Computed average: 90.0" in res["stdout"]
    assert "scores.csv" in res["sandbox_files"]
    assert "compute.py" in res["sandbox_files"]
    assert "summary.json" in res["sandbox_files"]

    # 3. Agent reads summary.json via sandbox read_file and verifies host secret was NOT leaked
    summary_text = sandbox_read_file.func(file_path="summary.json", state=state, config=cfg)
    assert '"average": 90.0' in summary_text
    assert '"leaked_key": null' in summary_text
    assert "sk-super-secret-host-key-12345" not in summary_text


def test_execute_python_blocks_dangerous_imports_and_host_escape():
    """Verify execute_python blocks subprocess/socket imports, os.system, and file access outside sandbox."""
    cfg = {"configurable": {"user_id": "user-jail"}}

    # 1. Blocked module import (subprocess)
    res_sub = json.loads(execute_python(code="import subprocess\nsubprocess.run(['ls'])", config=cfg))
    assert res_sub["status"] == "error"
    assert "Sandbox security violation" in res_sub["error"]

    # 2. Blocked module import (socket)
    res_sock = json.loads(execute_python(code="import socket\ns = socket.socket()", config=cfg))
    assert res_sock["status"] == "error"
    assert "Sandbox security violation" in res_sock["error"]

    # 3. Blocked os.system call
    res_os = json.loads(execute_python(code="import os\nos.system('id')", config=cfg))
    assert res_os["status"] == "error"
    assert "Sandbox security violation" in res_os["error"]

    # 4. Runtime audit hook blocks reading/writing outside the sandbox directory
    res_escape = json.loads(
        execute_python(
            code="with open('/etc/passwd', 'r') as f:\n    print(f.read()[:50])",
            config=cfg,
        )
    )
    assert res_escape["status"] == "error"
    assert "PermissionError" in (res_escape.get("stderr") or "")


def test_write_todos_and_all_builtin_tools_wired_in_graph():
    """Verify _build_graph wires write_todos, write_file, read_file, ls, and edit_file into async_create_deep_agent."""
    import deepagents.tools

    # Test write_todos directly
    todo_cmd = deepagents.tools.write_todos.func(
        todos=[
            {"content": "Step 1: Create script in sandbox", "status": "completed"},
            {"content": "Step 2: Run script with execute_python", "status": "in_progress"},
        ],
        tool_call_id="todo_call_1",
    )
    assert len(todo_cmd.update["todos"]) == 2
    assert todo_cmd.update["todos"][0]["status"] == "completed"
    assert todo_cmd.update["todos"][1]["status"] == "in_progress"

    # Verify _build_graph passes all 5 built-in tools to async_create_deep_agent
    mock_services = MagicMock()
    mock_services.rag_config = {"subagents": {"enabled": False, "agents": []}}
    mock_services.llm = MagicMock()

    with (
        patch("app.services.registry.get_services", return_value=mock_services),
        patch("app.agent.llm.get_llm_for_model", return_value=MagicMock()),
        patch("deepagents.async_create_deep_agent", return_value=MagicMock()) as mock_create_deep,
    ):
        from app.agent.graph import _build_graph

        _build_graph()
        mock_create_deep.assert_called_once()
        _, kwargs = mock_create_deep.call_args
        assert kwargs["builtin_tools"] == [
            "write_todos",
            "write_file",
            "read_file",
            "ls",
            "edit_file",
        ]
        assert deepagents.tools.ls is sandbox_ls
        assert deepagents.tools.read_file is sandbox_read_file
        assert deepagents.tools.write_file is sandbox_write_file
        assert deepagents.tools.edit_file is sandbox_edit_file
