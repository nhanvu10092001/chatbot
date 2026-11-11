"""Add thread files scoping: scope_type/thread_id on files, thread_files junction table.

Revision ID: g1h2i3j4k5l6
Revises: f8a9b0c1d2e3
Create Date: 2026-11-11 10:30:00.000000

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'g1h2i3j4k5l6'
down_revision = 'f8a9b0c1d2e3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Add scope columns to files table if not already present
    if "files" in existing_tables:
        existing_columns = {col["name"] for col in inspector.get_columns("files")}
        if "scope_type" not in existing_columns:
            op.add_column('files', sa.Column('scope_type', sa.String(20), nullable=False, server_default='global'))
        if "thread_id" not in existing_columns:
            op.add_column('files', sa.Column('thread_id', sa.String(36), nullable=True))

        existing_indexes = {idx["name"] for idx in inspector.get_indexes("files")}
        if "ix_files_scope_type" not in existing_indexes:
            op.create_index('ix_files_scope_type', 'files', ['scope_type'])
        if "ix_files_thread_id" not in existing_indexes:
            op.create_index('ix_files_thread_id', 'files', ['thread_id'])

    # 2. Create thread_files junction table if not already present
    if "thread_files" not in existing_tables:
        op.create_table(
            'thread_files',
            sa.Column('id', sa.String(36), primary_key=True, index=True),
            sa.Column('thread_id', sa.String(36), nullable=False, index=True),
            sa.Column('file_id', sa.String(36), nullable=False, index=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
            sa.Column('attached_at', sa.DateTime(), nullable=True),
            sa.UniqueConstraint('thread_id', 'file_id', name='uq_thread_file'),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "thread_files" in existing_tables:
        op.drop_table('thread_files')

    if "files" in existing_tables:
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("files")}
        if "ix_files_thread_id" in existing_indexes:
            op.drop_index('ix_files_thread_id', table_name='files')
        if "ix_files_scope_type" in existing_indexes:
            op.drop_index('ix_files_scope_type', table_name='files')

        existing_columns = {col["name"] for col in inspector.get_columns("files")}
        if "thread_id" in existing_columns:
            op.drop_column('files', 'thread_id')
        if "scope_type" in existing_columns:
            op.drop_column('files', 'scope_type')
