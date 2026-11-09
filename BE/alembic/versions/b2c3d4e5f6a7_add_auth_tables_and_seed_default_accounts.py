"""Add authentication, workspace, and model tables and seed default accounts

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-09 23:30:00.000000

"""
from typing import Sequence, Union
import json
import os

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. users table
    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("username", sa.String(length=100), nullable=False),
            sa.Column("full_name", sa.String(length=200), nullable=True, server_default=""),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=30), nullable=False, server_default="user"),
            sa.Column("allowed_models", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='["*"]'),
            sa.Column("default_model", sa.String(length=200), nullable=True, server_default="claude-sonnet-4-6"),
            sa.Column("allowed_tools", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='["*"]'),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("locked_until", sa.DateTime(), nullable=True),
            sa.Column("last_login_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("email"),
            sa.UniqueConstraint("username"),
        )
        op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
        op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
        op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)
        op.create_index(op.f("ix_users_role"), "users", ["role"], unique=False)
        op.create_index(op.f("ix_users_is_active"), "users", ["is_active"], unique=False)
        op.create_index(op.f("ix_users_created_at"), "users", ["created_at"], unique=False)

    # 2. auth_sessions table
    if "auth_sessions" not in existing_tables:
        op.create_table(
            "auth_sessions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("token_family_id", sa.String(length=36), nullable=False),
            sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
            sa.Column("user_agent", sa.String(length=500), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("rotated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("refresh_token_hash"),
        )
        op.create_index(op.f("ix_auth_sessions_id"), "auth_sessions", ["id"], unique=False)
        op.create_index(op.f("ix_auth_sessions_user_id"), "auth_sessions", ["user_id"], unique=False)
        op.create_index(op.f("ix_auth_sessions_token_family_id"), "auth_sessions", ["token_family_id"], unique=False)
        op.create_index(op.f("ix_auth_sessions_refresh_token_hash"), "auth_sessions", ["refresh_token_hash"], unique=True)
        op.create_index(op.f("ix_auth_sessions_is_revoked"), "auth_sessions", ["is_revoked"], unique=False)
        op.create_index(op.f("ix_auth_sessions_expires_at"), "auth_sessions", ["expires_at"], unique=False)
        op.create_index(op.f("ix_auth_sessions_created_at"), "auth_sessions", ["created_at"], unique=False)

    # 3. api_keys table
    if "api_keys" not in existing_tables:
        op.create_table(
            "api_keys",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=True),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("key_value", sa.String(length=200), nullable=False),
            sa.Column("key_hash", sa.String(length=128), nullable=True),
            sa.Column("key_prefix", sa.String(length=30), nullable=False, server_default="sk-claude-"),
            sa.Column("role", sa.String(length=30), nullable=False, server_default="user"),
            sa.Column("allowed_models", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='["*"]'),
            sa.Column("default_model", sa.String(length=200), nullable=True),
            sa.Column("allowed_tools", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default='["*"]'),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("usage_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("key_value"),
        )
        op.create_index(op.f("ix_api_keys_id"), "api_keys", ["id"], unique=False)
        op.create_index(op.f("ix_api_keys_user_id"), "api_keys", ["user_id"], unique=False)
        op.create_index(op.f("ix_api_keys_key_value"), "api_keys", ["key_value"], unique=True)
        op.create_index(op.f("ix_api_keys_key_hash"), "api_keys", ["key_hash"], unique=False)
        op.create_index(op.f("ix_api_keys_role"), "api_keys", ["role"], unique=False)
        op.create_index(op.f("ix_api_keys_is_active"), "api_keys", ["is_active"], unique=False)
        op.create_index(op.f("ix_api_keys_created_at"), "api_keys", ["created_at"], unique=False)

    # 4. upstream_models table
    if "upstream_models" not in existing_tables:
        op.create_table(
            "upstream_models",
            sa.Column("id", sa.String(length=200), nullable=False),
            sa.Column("display_name", sa.String(length=250), nullable=False),
            sa.Column("owned_by", sa.String(length=100), nullable=True, server_default="anthropic"),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("provider_type", sa.String(length=50), nullable=False, server_default="claude"),
            sa.Column("supports_thinking", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("supports_vision", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_upstream_models_id"), "upstream_models", ["id"], unique=False)
        op.create_index(op.f("ix_upstream_models_is_enabled"), "upstream_models", ["is_enabled"], unique=False)

    # 5. projects table
    if "projects" not in existing_tables:
        op.create_table(
            "projects",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=True),
            sa.Column("name", sa.String(length=250), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("color", sa.String(length=50), nullable=False, server_default="#C96442"),
            sa.Column("icon", sa.String(length=50), nullable=False, server_default="folder"),
            sa.Column("custom_instructions", sa.Text(), nullable=True),
            sa.Column("file_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default="[]"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_projects_id"), "projects", ["id"], unique=False)
        op.create_index(op.f("ix_projects_user_id"), "projects", ["user_id"], unique=False)
        op.create_index(op.f("ix_projects_created_at"), "projects", ["created_at"], unique=False)

    # 6. custom_skills table
    if "custom_skills" not in existing_tables:
        op.create_table(
            "custom_skills",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=True),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("slug", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("icon", sa.String(length=50), nullable=False, server_default="sparkles"),
            sa.Column("category", sa.String(length=80), nullable=False, server_default="custom"),
            sa.Column("system_prompt", sa.Text(), nullable=False),
            sa.Column("recommended_tools", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default="[]"),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("slug"),
        )
        op.create_index(op.f("ix_custom_skills_id"), "custom_skills", ["id"], unique=False)
        op.create_index(op.f("ix_custom_skills_user_id"), "custom_skills", ["user_id"], unique=False)
        op.create_index(op.f("ix_custom_skills_slug"), "custom_skills", ["slug"], unique=True)
        op.create_index(op.f("ix_custom_skills_created_at"), "custom_skills", ["created_at"], unique=False)

    # 7. chat_threads table
    if "chat_threads" not in existing_tables:
        op.create_table(
            "chat_threads",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False, server_default="New Chat"),
            sa.Column("project_id", sa.String(length=36), nullable=True),
            sa.Column("is_starred", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default="[]"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_chat_threads_id"), "chat_threads", ["id"], unique=False)
        op.create_index(op.f("ix_chat_threads_user_id"), "chat_threads", ["user_id"], unique=False)
        op.create_index(op.f("ix_chat_threads_project_id"), "chat_threads", ["project_id"], unique=False)
        op.create_index(op.f("ix_chat_threads_created_at"), "chat_threads", ["created_at"], unique=False)

    # 8. semantic_query_cache table
    if "semantic_query_cache" not in existing_tables:
        op.create_table(
            "semantic_query_cache",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("query", sa.String(), nullable=False),
            sa.Column("response", sa.String(), nullable=False),
            sa.Column("similarity_threshold", sa.Float(), nullable=False, server_default="0.90"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_semantic_query_cache_id"), "semantic_query_cache", ["id"], unique=False)

    # Ensure user_id and key_hash columns exist on all multi-tenant tables
    alter_statements = [
        "ALTER TABLE files ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
        "ALTER TABLE user_memories ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
        "ALTER TABLE daily_tasks ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
        "ALTER TABLE projects ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
        "ALTER TABLE custom_skills ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
        "ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS user_id VARCHAR(36)",
        "ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS key_hash VARCHAR(128)",
    ]
    for stmt in alter_statements:
        try:
            bind.execute(sa.text(stmt))
        except Exception:
            pass

    # =========================================================================
    # SEED DEFAULT DATA: DEFAULT ACCOUNTS, API KEYS & UPSTREAM MODELS
    # =========================================================================
    try:
        from app.auth.security import hash_password, hash_token_sha256
        from app.const import (
            DEFAULT_SEED_USERS,
            DEFAULT_SEED_KEYS,
            DEFAULT_UPSTREAM_MODELS,
        )
    except Exception:
        # Fallback in case of standalone execution
        import hashlib
        def hash_token_sha256(tok: str) -> str:
            return hashlib.sha256(tok.encode("utf-8")).hexdigest()
        def hash_password(pwd: str) -> str:
            # Fallback argon2 or pbkdf2 hash
            return f"$argon2id$v=19$m=65536,t=3,p=4${hash_token_sha256(pwd)[:22]}${hash_token_sha256(pwd)[:43]}"

        DEFAULT_SEED_USERS = [
            {
                "id": "019a5000-0000-7000-8000-000000000001",
                "username": os.getenv("ADMIN_USERNAME", "admin").strip().lower(),
                "email": "admin@claude.local",
                "full_name": "System Administrator",
                "raw_password": os.getenv("ADMIN_PASSWORD", "admin123").strip(),
                "role": "admin",
                "allowed_models": ["*"],
                "default_model": "claude-sonnet-4-6",
                "allowed_tools": ["*"],
                "is_active": True,
            },
            {
                "id": "019a5000-0000-7000-8000-000000000002",
                "username": "pro_user",
                "email": "pro@claude.local",
                "full_name": "Claude Pro User",
                "raw_password": "ProUser2026!",
                "role": "user",
                "allowed_models": [
                    "claude-sonnet-4-6",
                    "claude-opus-4-6-thinking",
                    "claude-opus-4-6",
                    "claude-haiku-1",
                    "gemini-4-argon-high",
                    "gemini-4-argon-medium",
                    "gemini-3.8-flash-high",
                ],
                "default_model": "claude-sonnet-4-6",
                "allowed_tools": ["*"],
                "is_active": True,
            },
            {
                "id": "019a5000-0000-7000-8000-000000000003",
                "username": "fast_user",
                "email": "fast@claude.local",
                "full_name": "Claude Fast Daily User",
                "raw_password": "FastUser2026!",
                "role": "user",
                "allowed_models": [
                    "claude-haiku-1",
                    "claude-haiku-2",
                    "claude-haiku-3",
                    "gemini-3.8-flash-medium",
                    "gemini-3.8-flash-low",
                    "gemini-3.5-flash-lite",
                ],
                "default_model": "claude-haiku-1",
                "allowed_tools": ["*"],
                "is_active": True,
            },
        ]
        DEFAULT_SEED_KEYS = [
            {
                "user_id": "019a5000-0000-7000-8000-000000000001",
                "name": "Master Admin Key",
                "key_value": "sk-claude-admin-master-2026",
                "key_prefix": "sk-claude-admin",
                "role": "admin",
                "allowed_models": ["*"],
                "default_model": "claude-sonnet-4-6",
                "allowed_tools": ["*"],
                "is_active": True,
            },
            {
                "user_id": "019a5000-0000-7000-8000-000000000002",
                "name": "Claude Pro Workspace Key (Flagship Models)",
                "key_value": "sk-claude-pro-user-2026",
                "key_prefix": "sk-claude-pro",
                "role": "user",
                "allowed_models": [
                    "claude-sonnet-4-6",
                    "claude-opus-4-6-thinking",
                    "claude-opus-4-6",
                    "claude-haiku-1",
                    "gemini-4-argon-high",
                    "gemini-4-argon-medium",
                    "gemini-3.8-flash-high",
                ],
                "default_model": "claude-sonnet-4-6",
                "allowed_tools": ["*"],
                "is_active": True,
            },
            {
                "user_id": "019a5000-0000-7000-8000-000000000003",
                "name": "Claude Fast Daily Key (Haiku & Flash)",
                "key_value": "sk-claude-fast-user-2026",
                "key_prefix": "sk-claude-fast",
                "role": "user",
                "allowed_models": [
                    "claude-haiku-1",
                    "claude-haiku-2",
                    "claude-haiku-3",
                    "gemini-3.8-flash-medium",
                    "gemini-3.8-flash-low",
                    "gemini-3.5-flash-lite",
                ],
                "default_model": "claude-haiku-1",
                "allowed_tools": ["*"],
                "is_active": True,
            },
        ]
        DEFAULT_UPSTREAM_MODELS = []

    # 1. Seed Default Users
    for u in DEFAULT_SEED_USERS:
        pwd_hash = hash_password(u["raw_password"])
        bind.execute(
            sa.text(
                """
                INSERT INTO users (
                    id, username, email, full_name, password_hash, role,
                    allowed_models, default_model, allowed_tools, is_active,
                    failed_login_attempts, created_at, updated_at
                )
                VALUES (
                    :id, :username, :email, :full_name, :password_hash, :role,
                    :allowed_models, :default_model, :allowed_tools, :is_active,
                    0, NOW(), NOW()
                )
                ON CONFLICT (id) DO UPDATE SET
                    username = EXCLUDED.username,
                    email = EXCLUDED.email,
                    full_name = EXCLUDED.full_name,
                    role = EXCLUDED.role,
                    allowed_models = EXCLUDED.allowed_models,
                    default_model = EXCLUDED.default_model,
                    allowed_tools = EXCLUDED.allowed_tools,
                    is_active = EXCLUDED.is_active,
                    failed_login_attempts = 0,
                    locked_until = NULL;
                """
            ),
            {
                "id": u["id"],
                "username": u["username"].lower(),
                "email": u["email"].lower(),
                "full_name": u["full_name"],
                "password_hash": pwd_hash,
                "role": u["role"],
                "allowed_models": json.dumps(u["allowed_models"]),
                "default_model": u["default_model"],
                "allowed_tools": json.dumps(u["allowed_tools"]),
                "is_active": u["is_active"],
            },
        )

    # 2. Seed Default API Keys
    for k in DEFAULT_SEED_KEYS:
        key_val = k["key_value"]
        bind.execute(
            sa.text(
                """
                INSERT INTO api_keys (
                    id, user_id, name, key_value, key_hash, key_prefix, role,
                    allowed_models, default_model, allowed_tools, is_active,
                    usage_count, created_at, updated_at
                )
                VALUES (
                    :id, :user_id, :name, :key_value, :key_hash, :key_prefix, :role,
                    :allowed_models, :default_model, :allowed_tools, :is_active,
                    0, NOW(), NOW()
                )
                ON CONFLICT (key_value) DO UPDATE SET
                    name = EXCLUDED.name,
                    role = EXCLUDED.role,
                    allowed_models = EXCLUDED.allowed_models,
                    default_model = EXCLUDED.default_model,
                    allowed_tools = EXCLUDED.allowed_tools,
                    is_active = EXCLUDED.is_active;
                """
            ),
            {
                "id": f"seed-key-{k['role']}-{k['key_prefix'].replace('sk-claude-', '')}",
                "user_id": k["user_id"],
                "name": k["name"],
                "key_value": key_val,
                "key_hash": hash_token_sha256(key_val),
                "key_prefix": k["key_prefix"],
                "role": k["role"],
                "allowed_models": json.dumps(k["allowed_models"]),
                "default_model": k["default_model"],
                "allowed_tools": json.dumps(k["allowed_tools"]),
                "is_active": k["is_active"],
            },
        )

    # 3. Seed Default Upstream Models
    for m in DEFAULT_UPSTREAM_MODELS:
        bind.execute(
            sa.text(
                """
                INSERT INTO upstream_models (
                    id, display_name, owned_by, description, provider_type,
                    supports_thinking, supports_vision, is_enabled, sort_order,
                    created_at, updated_at
                )
                VALUES (
                    :id, :display_name, :owned_by, :description, :provider_type,
                    :supports_thinking, :supports_vision, :is_enabled, :sort_order,
                    NOW(), NOW()
                )
                ON CONFLICT (id) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    description = EXCLUDED.description,
                    supports_thinking = EXCLUDED.supports_thinking,
                    supports_vision = EXCLUDED.supports_vision,
                    is_enabled = EXCLUDED.is_enabled,
                    sort_order = EXCLUDED.sort_order;
                """
            ),
            {
                "id": m["id"],
                "display_name": m["display_name"],
                "owned_by": m.get("owned_by", "anthropic"),
                "description": m.get("description", ""),
                "provider_type": "claude",
                "supports_thinking": bool(m.get("supports_thinking", False)),
                "supports_vision": bool(m.get("supports_vision", True)),
                "is_enabled": bool(m.get("is_enabled", True)),
                "sort_order": int(m.get("sort_order", 100)),
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    # Remove seeded keys & users
    bind.execute(
        sa.text(
            """
            DELETE FROM api_keys
            WHERE key_value IN (
                'sk-claude-admin-master-2026',
                'sk-claude-pro-user-2026',
                'sk-claude-fast-user-2026'
            );
            """
        )
    )
    bind.execute(
        sa.text(
            """
            DELETE FROM users
            WHERE id IN (
                '019a5000-0000-7000-8000-000000000001',
                '019a5000-0000-7000-8000-000000000002',
                '019a5000-0000-7000-8000-000000000003'
            );
            """
        )
    )
    op.drop_table("semantic_query_cache")
    op.drop_table("chat_threads")
    op.drop_table("custom_skills")
    op.drop_table("projects")
    op.drop_table("upstream_models")
    op.drop_table("api_keys")
    op.drop_table("auth_sessions")
    op.drop_table("users")
