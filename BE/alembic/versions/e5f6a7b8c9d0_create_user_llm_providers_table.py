"""Create user_llm_providers table linking users with multiple LLM providers and API keys.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-11-10 08:20:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import table, column, select
from datetime import datetime, timezone
import uuid

# revision identifiers, used by Alembic.
revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'user_llm_providers' not in tables:
        op.create_table(
            'user_llm_providers',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('provider_id', sa.String(length=50), nullable=False),
            sa.Column('api_key', sa.String(length=500), nullable=True),
            sa.Column('host', sa.String(length=500), nullable=True),
            sa.Column('selected_model', sa.String(length=200), nullable=True),
            sa.Column('models_cache', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['provider_id'], ['llm_providers.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('user_id', 'provider_id', name='uq_user_provider'),
        )
        op.create_index(op.f('ix_user_llm_providers_id'), 'user_llm_providers', ['id'], unique=False)
        op.create_index(op.f('ix_user_llm_providers_user_id'), 'user_llm_providers', ['user_id'], unique=False)
        op.create_index(op.f('ix_user_llm_providers_provider_id'), 'user_llm_providers', ['provider_id'], unique=False)
        op.create_index(op.f('ix_user_llm_providers_is_active'), 'user_llm_providers', ['is_active'], unique=False)

    # Migrate any existing provider configurations from users table to user_llm_providers
    try:
        users_table = table(
            'users',
            sa.column('id', sa.String),
            sa.column('llm_provider', sa.String),
            sa.column('llm_host', sa.String),
            sa.column('llm_api_key', sa.String),
            sa.column('llm_model', sa.String),
            sa.column('llm_models_cache', postgresql.JSONB),
        )
        user_prov_table = table(
            'user_llm_providers',
            sa.column('id', sa.String),
            sa.column('user_id', sa.String),
            sa.column('provider_id', sa.String),
            sa.column('api_key', sa.String),
            sa.column('host', sa.String),
            sa.column('selected_model', sa.String),
            sa.column('models_cache', postgresql.JSONB),
            sa.column('is_active', sa.Boolean),
            sa.column('created_at', sa.DateTime),
            sa.column('updated_at', sa.DateTime),
        )

        rows = conn.execute(
            select(
                users_table.c.id,
                users_table.c.llm_provider,
                users_table.c.llm_host,
                users_table.c.llm_api_key,
                users_table.c.llm_model,
                users_table.c.llm_models_cache,
            ).where(users_table.c.llm_provider.isnot(None), users_table.c.llm_model.isnot(None))
        ).fetchall()

        now = datetime.now(timezone.utc)
        for r in rows:
            uid, prov, host, key, model, cache = r
            if not prov or not model:
                continue
            # Check if already present in user_llm_providers
            exists = conn.execute(
                select(sa.text("1")).select_from(user_prov_table).where(
                    user_prov_table.c.user_id == uid,
                    user_prov_table.c.provider_id == prov,
                )
            ).scalar()
            if not exists:
                conn.execute(
                    user_prov_table.insert().values(
                        id=str(uuid.uuid4()),
                        user_id=uid,
                        provider_id=prov,
                        api_key=key,
                        host=host,
                        selected_model=model,
                        models_cache=cache or [],
                        is_active=True,
                        created_at=now,
                        updated_at=now,
                    )
                )
    except Exception as e:
        print(f"Migration note: Error copying existing user configs: {e}")


def downgrade() -> None:
    op.drop_index(op.f('ix_user_llm_providers_is_active'), table_name='user_llm_providers')
    op.drop_index(op.f('ix_user_llm_providers_provider_id'), table_name='user_llm_providers')
    op.drop_index(op.f('ix_user_llm_providers_user_id'), table_name='user_llm_providers')
    op.drop_index(op.f('ix_user_llm_providers_id'), table_name='user_llm_providers')
    op.drop_table('user_llm_providers')
