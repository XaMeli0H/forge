"""перенос старых «Задач» в доску «Входящие»

Revision ID: 0012
Revises: 0011
Create Date: 2026-08-23

Таблица tasks остаётся нетронутой: пока не убедились, что всё перенеслось,
дропать единственный оригинал данных нельзя. Дроп — отдельным решением позже.
"""
from typing import Sequence, Union

from alembic import op

from app.inbox_migration import migrate_tasks_to_inbox

revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    migrate_tasks_to_inbox(op.get_bind())


def downgrade() -> None:
    # Карточки уедут каскадом вместе с доской и колонками.
    op.execute("delete from boards where name = 'Входящие' and goal_id is null")
