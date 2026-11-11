"""Unit tests for Thread File Scoping, Per-Thread Limit (10), Activation Toggle, Cascade Delete, and Cross-Thread Isolation."""

import sys
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure BE root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.storage import StorageFile
from app.models.thread_file import ThreadFile
from app.models.workspace import ChatThread
from app.agent.tools.scope import _get_turn_scope, _resolve_effective_file_ids
from app.agent.tools.mcp_client import _extract_serializable_configurable
from app.services.thread_file_service import (
    MAX_FILES_PER_THREAD,
    ThreadFileAccessError,
    ThreadFileLimitError,
    attach_file_to_thread,
    check_thread_file_capacity,
    delete_all_thread_files,
    list_thread_files,
    remove_file_from_thread,
    resolve_turn_file_scope,
    toggle_thread_file,
)


@pytest.fixture()
def sqlite_db():
    """Isolated in-memory SQLite session with ChatThread, StorageFile, and ThreadFile tables."""
    engine = create_engine("sqlite:///:memory:")
    # SQLite supports JSON via SQLAlchemy 2, compile JSONB as JSON for in-memory testing
    from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler

    if not hasattr(SQLiteTypeCompiler, "visit_JSONB"):
        SQLiteTypeCompiler.visit_JSONB = SQLiteTypeCompiler.visit_JSON  # type: ignore[attr-defined]

    ChatThread.__table__.create(bind=engine)
    StorageFile.__table__.create(bind=engine)
    ThreadFile.__table__.create(bind=engine)

    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def _make_file(
    db,
    file_id: str,
    user_id: str = "user-1",
    filename: str = "doc.pdf",
    scope_type: str = "global",
    thread_id: str | None = None,
    status: str = "indexed",
) -> StorageFile:
    f = StorageFile(
        id=file_id,
        user_id=user_id,
        filename=filename,
        file_type="document",
        mime_type="application/pdf",
        extension=".pdf",
        file_size=1024,
        minio_key=f"files/{file_id}_{filename}",
        status=status,
        scope_type=scope_type,
        thread_id=thread_id,
    )
    db.add(f)
    db.commit()
    return f


def test_attach_toggle_and_cross_thread_isolation(sqlite_db):
    # Thread A and Thread B owned by user-1
    t_a = ChatThread(id="thread-a", user_id="user-1", title="Thread A", messages=[])
    t_b = ChatThread(id="thread-b", user_id="user-1", title="Thread B", messages=[])
    sqlite_db.add_all([t_a, t_b])
    sqlite_db.commit()

    global_file = _make_file(sqlite_db, "global-1", filename="company_kb.pdf", scope_type="global")
    thread_a_file = _make_file(
        sqlite_db,
        "tf-a1",
        filename="secret_a.pdf",
        scope_type="thread",
        thread_id="thread-a",
    )

    # 1. Attach thread_a_file to Thread A
    res_a = attach_file_to_thread("thread-a", thread_a_file.id, user_id="user-1", db=sqlite_db)
    assert res_a["file_id"] == "tf-a1"
    assert res_a["is_active"] is True
    assert res_a["scope_type"] == "thread"
    assert res_a["thread_file_id"]

    # 2. Global file can ALSO be pinned to Thread B
    res_global_pin = attach_file_to_thread("thread-b", global_file.id, user_id="user-1", db=sqlite_db)
    assert res_global_pin["file_id"] == "global-1"
    assert res_global_pin["scope_type"] == "global"

    # 3. Thread B CANNOT attach Thread A's thread-scoped file
    with pytest.raises(ThreadFileAccessError):
        attach_file_to_thread("thread-b", thread_a_file.id, user_id="user-1", db=sqlite_db)

    # 4. Scope resolution in Thread A merges global per-turn selection + active thread files
    eff_a, tf_ids_a, _ = resolve_turn_file_scope(
        selected_file_ids=["global-1"],
        last_attachments=None,
        thread_id="thread-a",
        user_id="user-1",
        db=sqlite_db,
    )
    assert set(eff_a) == {"global-1", "tf-a1"}
    assert tf_ids_a == ["tf-a1"]

    # 5. Cross-Thread Isolation: if client in Thread B tries to sneak "tf-a1" via selected_file_ids or attachments, it is STRIPPED!
    eff_b, tf_ids_b, allowed_att_b = resolve_turn_file_scope(
        selected_file_ids=["tf-a1"],
        last_attachments=[{"file_id": "tf-a1", "filename": "secret_a.pdf"}],
        thread_id="thread-b",
        user_id="user-1",
        db=sqlite_db,
    )
    assert "tf-a1" not in eff_b
    assert allowed_att_b == []
    assert eff_b == ["global-1"]  # only Thread B's pinned global file

    # 6. Deactivating tf-a1 in Thread A immediately removes it from Thread A's scope
    toggled = toggle_thread_file("thread-a", "tf-a1", is_active=False, db=sqlite_db)
    assert toggled["is_active"] is False

    eff_a_after, tf_ids_a_after, _ = resolve_turn_file_scope(
        selected_file_ids=["tf-a1"],  # even if stale client state sent it!
        last_attachments=None,
        thread_id="thread-a",
        user_id="user-1",
        db=sqlite_db,
    )
    assert eff_a_after == []
    assert tf_ids_a_after == []


def test_max_10_files_per_thread_limit(sqlite_db):
    for i in range(MAX_FILES_PER_THREAD):
        fid = f"tf-{i}"
        _make_file(sqlite_db, fid, scope_type="thread", thread_id="thread-limit")
        attach_file_to_thread(
            "thread-limit",
            fid,
            user_id="user-1",
            db=sqlite_db,
            auto_create_thread=True,
        )

    assert len(list_thread_files("thread-limit", db=sqlite_db)) == 10

    # 11th file must fail capacity check and attach check
    with pytest.raises(ThreadFileLimitError):
        check_thread_file_capacity("thread-limit", "user-1", db=sqlite_db)

    extra = _make_file(sqlite_db, "tf-11", scope_type="thread", thread_id="thread-limit")
    with pytest.raises(ThreadFileLimitError):
        attach_file_to_thread("thread-limit", extra.id, user_id="user-1", db=sqlite_db)


def test_remove_and_cascade_delete_thread_files(sqlite_db):
    t = ChatThread(id="thread-del", user_id="user-1", title="Delete Me", messages=[])
    sqlite_db.add(t)
    sqlite_db.commit()

    gf = _make_file(sqlite_db, "g-keep", scope_type="global")
    tf1 = _make_file(sqlite_db, "t-del-1", scope_type="thread", thread_id="thread-del")
    tf2 = _make_file(sqlite_db, "t-del-2", scope_type="thread", thread_id="thread-del")

    attach_file_to_thread("thread-del", gf.id, user_id="user-1", db=sqlite_db)
    attach_file_to_thread("thread-del", tf1.id, user_id="user-1", db=sqlite_db)
    attach_file_to_thread("thread-del", tf2.id, user_id="user-1", db=sqlite_db)

    # Removing a pinned global file ONLY detaches it without deleting StorageFile
    removed_g, del_info_g = remove_file_from_thread("thread-del", gf.id, user_id="user-1", db=sqlite_db)
    assert removed_g is True
    assert del_info_g is None
    assert sqlite_db.query(StorageFile).filter_by(id="g-keep").first().status == "indexed"

    # Removing a thread-scoped file marks it 'deleting' and returns Kafka delete metadata
    removed_t1, del_info_t1 = remove_file_from_thread("thread-del", tf1.id, user_id="user-1", db=sqlite_db)
    assert removed_t1 is True
    assert del_info_t1 is not None
    assert del_info_t1["doc_id"] == "t-del-1"
    assert sqlite_db.query(StorageFile).filter_by(id="t-del-1").first().status == "deleting"

    # Re-pin global file and delete the entire thread -> cascade deletes thread files via Kafka payload, keeps global file!
    attach_file_to_thread("thread-del", gf.id, user_id="user-1", db=sqlite_db)
    kafka_to_delete = delete_all_thread_files("thread-del", "user-1", db=sqlite_db)
    deleted_ids = {item["doc_id"] for item in kafka_to_delete}
    assert "t-del-2" in deleted_ids
    assert "g-keep" not in deleted_ids
    assert sqlite_db.query(StorageFile).filter_by(id="g-keep").first().status == "indexed"
    assert sqlite_db.query(ThreadFile).filter_by(thread_id="thread-del").count() == 0


def test_agent_scope_and_mcp_forwarding():
    cfg = {
        "configurable": {
            "user_id": "user-1",
            "selected_file_ids": ["global-1"],
            "thread_file_ids": ["thread-f1", "global-1"],
            "thread_id": "thread-1",
            "strict_empty_file_scope": True,
        }
    }
    is_scoped, allowed = _get_turn_scope(cfg)
    assert is_scoped is True
    assert allowed == ["global-1", "thread-f1"]

    ok, effective, unauth = _resolve_effective_file_ids("other-thread-file", None, cfg)
    assert ok is False
    assert effective == []
    assert unauth == ["other-thread-file"]

    serialized = _extract_serializable_configurable(cfg)
    assert serialized["thread_file_ids"] == ["thread-f1", "global-1"]
    assert serialized["thread_id"] == "thread-1"
