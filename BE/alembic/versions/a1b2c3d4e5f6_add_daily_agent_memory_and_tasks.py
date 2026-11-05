"""Add user_memories and daily_tasks tables with UUIDv7 primary keys

Revision ID: a1b2c3d4e5f6
Revises: f7a8b9c0d1e2
Create Date: 2026-11-05 10:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "f7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "user_memories" not in existing_tables:
        op.create_table(
            "user_memories",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("category", sa.String(length=50), nullable=False, server_default="fact"),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("importance", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_user_memories_id"), "user_memories", ["id"], unique=False)
        op.create_index(op.f("ix_user_memories_category"), "user_memories", ["category"], unique=False)
        op.create_index(op.f("ix_user_memories_importance"), "user_memories", ["importance"], unique=False)
        op.create_index(op.f("ix_user_memories_created_at"), "user_memories", ["created_at"], unique=False)

    if "daily_tasks" not in existing_tables:
        op.create_table(
            "daily_tasks",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=500), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="todo"),
            sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"),
            sa.Column("due_date", sa.String(length=100), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_daily_tasks_id"), "daily_tasks", ["id"], unique=False)
        op.create_index(op.f("ix_daily_tasks_status"), "daily_tasks", ["status"], unique=False)
        op.create_index(op.f("ix_daily_tasks_priority"), "daily_tasks", ["priority"], unique=False)
        op.create_index(op.f("ix_daily_tasks_created_at"), "daily_tasks", ["created_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "daily_tasks" in existing_tables:
        op.drop_table("daily_tasks")
    if "user_memories" in existing_tables:
        op.drop_table("user_memories")
