"""add_rag_columns_to_thread_files

Revision ID: c3d4e5f6a7b8
Revises: 82a86a2ef93e
Create Date: 2026-03-04 19:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'thread_files',
        sa.Column('is_indexed', sa.Boolean(), nullable=True, server_default='false'),
    )
    op.add_column(
        'thread_files',
        sa.Column('collection_name', sa.String(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('thread_files', 'collection_name')
    op.drop_column('thread_files', 'is_indexed')
