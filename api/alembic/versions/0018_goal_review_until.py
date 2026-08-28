"""предел повторов сверок цели

Revision ID: 0018
Revises: 0016
Create Date: 2026-08-28

Поле «Повторять до» в проработке цели показывалось, но сохранять его было
некуда: у цели были только review_rule и review_next_on. Колонка — та же по
смыслу, что cards.repeat_until.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('goals', sa.Column('review_until', sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column('goals', 'review_until')
