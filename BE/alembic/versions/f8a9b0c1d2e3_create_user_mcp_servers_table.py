"""Create user_mcp_servers table for user-managed Model Context Protocol servers.

Revision ID: f8a9b0c1d2e3
Revises: e5f6a7b8c9d0
Create Date: 2026-11-10 18:55:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'f8a9b0c1d2e3'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'user_mcp_servers' not in tables:
        op.create_table(
            'user_mcp_servers',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('name', sa.String(length=120), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('transport_type', sa.String(length=30), nullable=False, server_default='sse'),
            sa.Column('url', sa.String(length=1000), nullable=True),
            sa.Column('command', sa.String(length=500), nullable=True),
            sa.Column('args', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=True),
            sa.Column('env', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=True),
            sa.Column('headers', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='disconnected'),
            sa.Column('last_error', sa.Text(), nullable=True),
            sa.Column('tools_cache', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_user_mcp_servers_id'), 'user_mcp_servers', ['id'], unique=False)
        op.create_index(op.f('ix_user_mcp_servers_user_id'), 'user_mcp_servers', ['user_id'], unique=False)
        op.create_index(op.f('ix_user_mcp_servers_is_active'), 'user_mcp_servers', ['is_active'], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'user_mcp_servers' in tables:
        op.drop_index(op.f('ix_user_mcp_servers_is_active'), table_name='user_mcp_servers')
        op.drop_index(op.f('ix_user_mcp_servers_user_id'), table_name='user_mcp_servers')
        op.drop_index(op.f('ix_user_mcp_servers_id'), table_name='user_mcp_servers')
        op.drop_table('user_mcp_servers')
