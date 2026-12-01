"""add teacher coordinates and map link

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'teacher_profile_table',
        sa.Column('latitude', sa.Numeric(10, 7), nullable=True),
    )
    op.add_column(
        'teacher_profile_table',
        sa.Column('longitude', sa.Numeric(10, 7), nullable=True),
    )
    op.add_column(
        'teacher_profile_table',
        sa.Column('google_map_link', sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('teacher_profile_table', 'google_map_link')
    op.drop_column('teacher_profile_table', 'longitude')
    op.drop_column('teacher_profile_table', 'latitude')