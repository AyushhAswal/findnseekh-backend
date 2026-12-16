"""add teacher rating and reviews count

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'teacher_profile_table',
        sa.Column('rating', sa.Numeric(2, 1), nullable=True),
    )
    op.add_column(
        'teacher_profile_table',
        sa.Column('reviews_count', sa.Integer(), nullable=False, server_default='0'),
    )
    op.create_index(
        'ix_teacher_profile_table_rating',
        'teacher_profile_table',
        ['rating'],
    )


def downgrade() -> None:
    op.drop_index('ix_teacher_profile_table_rating', table_name='teacher_profile_table')
    op.drop_column('teacher_profile_table', 'reviews_count')
    op.drop_column('teacher_profile_table', 'rating')
