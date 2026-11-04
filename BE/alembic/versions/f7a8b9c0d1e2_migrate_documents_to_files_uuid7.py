"""Migrate documents table to unified files table with UUIDv7 primary key

Revision ID: f7a8b9c0d1e2
Revises: e0395f031cb8
Create Date: 2026-11-04 21:00:00.000000

"""
from typing import Sequence, Union
import json
import mimetypes
import os
import time
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, Sequence[str], None] = "e0395f031cb8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _generate_uuid7_str() -> str:
    nanoseconds = time.time_ns()
    timestamp_ms = nanoseconds // 1_000_000
    rand_bytes = os.urandom(10)
    rand_a = int.from_bytes(rand_bytes[:2], "big") & 0x0FFF
    rand_b = int.from_bytes(rand_bytes[2:], "big") & ((1 << 62) - 1)
    uuid_int = (timestamp_ms & 0xFFFFFFFFFFFF) << 80
    uuid_int |= 0x7 << 76
    uuid_int |= rand_a << 64
    uuid_int |= 0x2 << 62
    uuid_int |= rand_b
    return str(uuid.UUID(int=uuid_int))


def _infer_file_type(filename: str) -> tuple[str, str, str]:
    ext = os.path.splitext(filename or "")[1].lower()
    mime, _ = mimetypes.guess_type(filename or "")
    mime = mime or "application/octet-stream"
    if ext in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff", ".tif"}:
        ftype = "image"
    elif ext in {".csv", ".xlsx", ".xls"}:
        ftype = "spreadsheet"
    elif ext in {".pptx", ".ppt"}:
        ftype = "presentation"
    elif ext in {
        ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs",
        ".cpp", ".c", ".h", ".hpp", ".cs", ".rb", ".php", ".sql",
        ".sh", ".yaml", ".yml", ".json", ".toml",
    }:
        ftype = "code"
    else:
        ftype = "document"
    return ftype, mime, ext


def upgrade() -> None:
    """Create unified files table (UUIDv7 PK), migrate existing documents, and drop legacy tables."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "files" not in existing_tables:
        op.create_table(
            "files",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("filename", sa.String(length=500), nullable=False),
            sa.Column("file_type", sa.String(length=50), nullable=False, server_default="document"),
            sa.Column("mime_type", sa.String(length=120), nullable=False, server_default="application/octet-stream"),
            sa.Column("extension", sa.String(length=20), nullable=False, server_default=""),
            sa.Column("file_size", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("minio_key", sa.String(length=500), nullable=False),
            sa.Column("thumbnail_key", sa.String(length=500), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=True, server_default="pending"),
            sa.Column("chunk_count", sa.Integer(), nullable=True, server_default="0"),
            sa.Column("width", sa.Integer(), nullable=True),
            sa.Column("height", sa.Integer(), nullable=True),
            sa.Column("caption", sa.Text(), nullable=True),
            sa.Column("ocr_text", sa.Text(), nullable=True),
            sa.Column("extracted_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default="{}"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("minio_key"),
        )
        op.create_index(op.f("ix_files_id"), "files", ["id"], unique=False)
        op.create_index(op.f("ix_files_file_type"), "files", ["file_type"], unique=False)
        op.create_index(op.f("ix_files_status"), "files", ["status"], unique=False)
        op.create_index(op.f("ix_files_created_at"), "files", ["created_at"], unique=False)

    # Migrate rows from legacy documents table if present
    if "documents" in existing_tables:
        rows = bind.execute(
            sa.text(
                "SELECT id, filename, minio_key, status, entity_count, created_at FROM documents ORDER BY id ASC"
            )
        ).fetchall()

        has_pg_embedding = "langchain_pg_embedding" in existing_tables

        for row in rows:
            old_id, filename, minio_key, status, entity_count, created_at = row
            new_file_id = _generate_uuid7_str()
            ftype, mime, ext = _infer_file_type(filename)

            bind.execute(
                sa.text(
                    """
                    INSERT INTO files (
                        id, filename, file_type, mime_type, extension, file_size,
                        minio_key, status, chunk_count, extracted_metadata, created_at, updated_at
                    )
                    VALUES (
                        :id, :filename, :file_type, :mime_type, :extension, 0,
                        :minio_key, :status, :chunk_count, :extracted_metadata, :created_at, :updated_at
                    )
                    ON CONFLICT (minio_key) DO NOTHING
                    """
                ),
                {
                    "id": new_file_id,
                    "filename": filename,
                    "file_type": ftype,
                    "mime_type": mime,
                    "extension": ext,
                    "minio_key": minio_key,
                    "status": status or "indexed",
                    "chunk_count": entity_count or 0,
                    "extracted_metadata": json.dumps({"migrated_from_doc_id": old_id}),
                    "created_at": created_at,
                    "updated_at": created_at,
                },
            )

            # Stamp existing vector chunks with the new UUIDv7 file_id
            if has_pg_embedding:
                bind.execute(
                    sa.text(
                        """
                        UPDATE langchain_pg_embedding
                        SET cmetadata = (
                            COALESCE(cmetadata::jsonb, '{}'::jsonb)
                            || jsonb_build_object('file_id', CAST(:file_id AS text), 'unique_filename', CAST(:file_id AS text))
                        )::json
                        WHERE cmetadata::jsonb ->> 'filename' = :filename
                           OR cmetadata::jsonb ->> 'unique_filename' = :filename
                        """
                    ),
                    {"file_id": new_file_id, "filename": filename},
                )

        # Drop legacy tables
        op.drop_table("documents")

    if "document_groups" in existing_tables:
        op.drop_table("document_groups")


def downgrade() -> None:
    """Recreate legacy documents table and drop files table."""
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("minio_key", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=True),
        sa.Column("entity_count", sa.Integer(), nullable=True),
        sa.Column("relationship_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("minio_key"),
    )
    op.create_index(op.f("ix_documents_id"), "documents", ["id"], unique=False)
    op.drop_index(op.f("ix_files_created_at"), table_name="files")
    op.drop_index(op.f("ix_files_status"), table_name="files")
    op.drop_index(op.f("ix_files_file_type"), table_name="files")
    op.drop_index(op.f("ix_files_id"), table_name="files")
    op.drop_table("files")
