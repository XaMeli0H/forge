"""задачи целей встают под своими целями

Revision ID: 0016
Revises: 0015
Create Date: 2026-08-26

Схему не трогает — только порядок карточек внутри колонок. Дальше порядок
держит card_ops.regroup_column при каждой правке состава колонки, а эта
ревизия разбирает то, что легло на доски до неё.

downgrade пуст: прежний порядок нигде не сохранён, да и восстанавливать в нём
нечего — это расположение карточек, а не данные.
"""
from typing import Sequence, Union

from alembic import op

from app.board_regroup_migration import regroup_all_columns

revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    regroup_all_columns(op.get_bind())


def downgrade() -> None:
    pass
