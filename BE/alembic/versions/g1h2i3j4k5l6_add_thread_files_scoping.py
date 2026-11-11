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
    # Add scope columns to files table
    op.add_column('files', sa.Column('scope_type', sa.String(20), nullable=False, server_default='global'))
    op.add_column('files', sa.Column('thread_id', sa.String(36), nullable=True))
    op.create_index('ix_files_scope_type', 'files', ['scope_type'])
    op.create_index('ix_files_thread_id', 'files', ['thread_id'])

    # Create thread_files junction table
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
    op.drop_table('thread_files')
    op.drop_index('ix_files_thread_id', table_name='files')
    op.drop_index('ix_files_scope_type', table_name='files')
    op.drop_column('files', 'thread_id')
    op.drop_column('files', 'scope_type')
