"""investments and investment value log

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-05 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'investments',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('kind', sa.Text(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('ticker', sa.Text(), nullable=True),
        sa.Column('quantity', sa.Numeric(18, 8), nullable=True),
        sa.Column('cost_minor', sa.BigInteger(), nullable=False),
        sa.Column('unit_price_minor', sa.BigInteger(), nullable=True),
        sa.Column('value_minor', sa.BigInteger(), nullable=False),
        sa.Column('price_source', sa.Text(), nullable=False),
        sa.Column('last_priced_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('alert_price_minor', sa.BigInteger(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('investments_pkey')),
    )
    op.create_table(
        'investment_value_log',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('investment_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('value_minor', sa.BigInteger(), nullable=False),
        sa.Column('cost_minor', sa.BigInteger(), nullable=False),
        sa.Column('value_base_minor', sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ['investment_id'], ['investments.id'],
            name=op.f('investment_value_log_investment_id_fkey'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('investment_value_log_pkey')),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('investment_value_log')
    op.drop_table('investments')
