"""category.kind (расходные / доходные категории)

Revision ID: 0011
Revises: 0010
Create Date: 2026-08-23 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('categories', sa.Column(
        'kind', sa.Text(), nullable=False, server_default='expense'))
    # Существующие категории почти все расходные — правим только две известные.
    # Дальше их держит в актуальном виде сид (app/seed.py).
    op.execute("UPDATE categories SET kind = 'income' WHERE name = 'Доход'")
    op.execute("UPDATE categories SET kind = 'transfer' WHERE name = 'Переводы'")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('categories', 'kind')
