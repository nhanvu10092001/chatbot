"""Add per-user LLM provider and model settings columns to users table

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-11-10 07:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "users" in existing_tables:
        existing_columns = {col["name"] for col in inspector.get_columns("users")}

        if "llm_provider" not in existing_columns:
            op.add_column("users", sa.Column("llm_provider", sa.String(length=50), nullable=True))
        if "llm_host" not in existing_columns:
            op.add_column("users", sa.Column("llm_host", sa.String(length=500), nullable=True))
        if "llm_api_key" not in existing_columns:
            op.add_column("users", sa.Column("llm_api_key", sa.String(length=500), nullable=True))
        if "llm_model" not in existing_columns:
            op.add_column("users", sa.Column("llm_model", sa.String(length=200), nullable=True))
        if "llm_models_cache" not in existing_columns:
            op.add_column(
                "users",
                sa.Column(
                    "llm_models_cache",
                    postgresql.JSONB(astext_type=sa.Text()),
                    nullable=True,
                    server_default=sa.text("'[]'::jsonb"),
                ),
            )
        if "llm_configs" not in existing_columns:
            op.add_column(
                "users",
                sa.Column(
                    "llm_configs",
                    postgresql.JSONB(astext_type=sa.Text()),
                    nullable=True,
                    server_default=sa.text("'{}'::jsonb"),
                ),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "users" in existing_tables:
        existing_columns = {col["name"] for col in inspector.get_columns("users")}
        for col in ["llm_configs", "llm_models_cache", "llm_model", "llm_api_key", "llm_host", "llm_provider"]:
            if col in existing_columns:
                op.drop_column("users", col)
