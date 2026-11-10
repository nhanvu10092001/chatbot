"""Create llm_providers table and seed supported LangChain providers.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-11-10 08:06:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import table, column, select
from datetime import datetime, timezone

# revision identifiers, used by Alembic.
revision = 'd4e5f6a7b8c9'
down_revision = 'c3d4e5f6a7b8'
branch_labels = None
depends_on = None

DEFAULT_PROVIDERS = [
    {
        "id": "openai",
        "name": "OpenAI",
        "default_host": "https://api.openai.com/v1",
        "requires_api_key": True,
        "key_prefix_hint": "sk-...",
        "description": "Các mô hình GPT-4o, GPT-4o-mini, o1, o3-mini từ OpenAI",
        "icon": "bot",
        "is_enabled": True,
        "sort_order": 1,
    },
    {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "default_host": "https://api.anthropic.com",
        "requires_api_key": True,
        "key_prefix_hint": "sk-ant-...",
        "description": "Mô hình Claude 3.5 Sonnet, Claude 3.5 Haiku, Claude 3 Opus",
        "icon": "sparkles",
        "is_enabled": True,
        "sort_order": 2,
    },
    {
        "id": "google_genai",
        "name": "Google Gemini",
        "default_host": "https://generativelanguage.googleapis.com",
        "requires_api_key": True,
        "key_prefix_hint": "AIza...",
        "description": "Mô hình Gemini 2.0 Flash, Gemini 1.5 Pro, Gemini 1.5 Flash",
        "icon": "zap",
        "is_enabled": True,
        "sort_order": 3,
    },
    {
        "id": "groq",
        "name": "Groq",
        "default_host": "https://api.groq.com/openai/v1",
        "requires_api_key": True,
        "key_prefix_hint": "gsk_...",
        "description": "Suy luận siêu tốc trên chip LPU (Llama 3.3, Mixtral, DeepSeek Distill)",
        "icon": "gauge",
        "is_enabled": True,
        "sort_order": 4,
    },
    {
        "id": "mistral",
        "name": "Mistral AI",
        "default_host": "https://api.mistral.ai/v1",
        "requires_api_key": True,
        "key_prefix_hint": "...",
        "description": "Mô hình Mistral Large, Codestral, Mistral Small, Pixtral",
        "icon": "wind",
        "is_enabled": True,
        "sort_order": 5,
    },
    {
        "id": "ollama",
        "name": "Ollama (Local / Remote)",
        "default_host": "http://localhost:11434",
        "requires_api_key": False,
        "key_prefix_hint": "Không bắt buộc",
        "description": "Mô hình mã nguồn mở chạy local/remote (Llama 3.2, Qwen 2.5, DeepSeek R1)",
        "icon": "server",
        "is_enabled": True,
        "sort_order": 6,
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "default_host": "https://api.deepseek.com",
        "requires_api_key": True,
        "key_prefix_hint": "sk-...",
        "description": "DeepSeek-V3 (chat) và DeepSeek-R1 (suy luận sâu) chính hãng",
        "icon": "brain",
        "is_enabled": True,
        "sort_order": 7,
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "default_host": "https://openrouter.ai/api/v1",
        "requires_api_key": True,
        "key_prefix_hint": "sk-or-...",
        "description": "Cổng kết nối hơn 200+ mô hình hàng đầu thế giới",
        "icon": "globe",
        "is_enabled": True,
        "sort_order": 8,
    },
    {
        "id": "together",
        "name": "Together AI",
        "default_host": "https://api.together.xyz/v1",
        "requires_api_key": True,
        "key_prefix_hint": "...",
        "description": "Mô hình Llama 3.1, Qwen và các checkpoint opensource trên Together Cloud",
        "icon": "layers",
        "is_enabled": True,
        "sort_order": 9,
    },
    {
        "id": "custom_openai",
        "name": "Custom OpenAI-Compatible",
        "default_host": "http://localhost:8000/v1",
        "requires_api_key": False,
        "key_prefix_hint": "Tùy chọn",
        "description": "Tương thích API OpenAI (vLLM, LM Studio, LiteLLM, FastChat, TGI)",
        "icon": "cpu",
        "is_enabled": True,
        "sort_order": 10,
    },
]


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'llm_providers' not in tables:
        op.create_table(
            'llm_providers',
            sa.Column('id', sa.String(length=50), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('default_host', sa.String(length=255), nullable=False),
            sa.Column('requires_api_key', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('key_prefix_hint', sa.String(length=50), nullable=True),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('icon', sa.String(length=50), nullable=True, server_default='bot'),
            sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_llm_providers_id'), 'llm_providers', ['id'], unique=False)
        op.create_index(op.f('ix_llm_providers_is_enabled'), 'llm_providers', ['is_enabled'], unique=False)

    # 2. Seed initial supported LangChain providers
    llm_providers_table = table(
        'llm_providers',
        sa.column('id', sa.String),
        sa.column('name', sa.String),
        sa.column('default_host', sa.String),
        sa.column('requires_api_key', sa.Boolean),
        sa.column('key_prefix_hint', sa.String),
        sa.column('description', sa.Text),
        sa.column('icon', sa.String),
        sa.column('is_enabled', sa.Boolean),
        sa.column('sort_order', sa.Integer),
        sa.column('created_at', sa.DateTime),
        sa.column('updated_at', sa.DateTime),
    )

    now = datetime.now(timezone.utc)
    for p in DEFAULT_PROVIDERS:
        existing = conn.execute(
            select(sa.text("1")).select_from(llm_providers_table).where(llm_providers_table.c.id == p["id"])
        ).scalar()
        if not existing:
            op.bulk_insert(llm_providers_table, [{**p, "created_at": now, "updated_at": now}])


def downgrade() -> None:
    op.drop_index(op.f('ix_llm_providers_is_enabled'), table_name='llm_providers')
    op.drop_index(op.f('ix_llm_providers_id'), table_name='llm_providers')
    op.drop_table('llm_providers')
