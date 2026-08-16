"""роли операций: якорь компенсации

Revision ID: 0009
Revises: 0008
Create Date: 2026-08-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('transactions', sa.Column('offsets_transaction_id', UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_tx_offsets_tx', 'transactions', 'transactions',
        ['offsets_transaction_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_tx_offsets_tx', 'transactions', type_='foreignkey')
    op.drop_column('transactions', 'offsets_transaction_id')
