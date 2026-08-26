"""Разовая перестановка: задачи целей встают под своими целями.

Новые и перенесённые карточки раскладывает card_ops.regroup_column, но уже
лежащие на досках задачи она не тронет — их порядок записан до появления
группировки. Отсюда бэкфилл: один раз пересобрать порядок каждой колонки.

Функция, а не тело alembic-ревизии, по той же причине, что и остальные
переносы: живые данные стоит уметь прогнать тестом. Работает на Core SQL и
синхронном соединении — в том виде, в каком её отдаёт op.get_bind().

Идемпотентна: повторный запуск на уже сгруппированной колонке ничего не пишет.
"""
from collections import defaultdict

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from app.board_group import group_under_goals


def regroup_all_columns(conn: Connection) -> int:
    """Пересобрать порядок всех колонок. Возвращает число изменённых колонок."""
    cards = conn.execute(sa.text(
        "select id, column_id, goal_id from cards"
        " where column_id is not null and archived_at is null"
        " order by column_id, sort_order, created_at")).all()
    goals = conn.execute(sa.text(
        "select id, card_id from goals where card_id is not null")).all()

    goal_card = {g.id: g.card_id for g in goals}
    order_by_column: dict[object, list] = defaultdict(list)
    serves: dict[object, object] = {}
    for c in cards:
        order_by_column[c.column_id].append(c.id)
        if c.goal_id is not None:
            serves[c.id] = c.goal_id

    changed = 0
    for order in order_by_column.values():
        present = set(order)
        here = {gid: cid for gid, cid in goal_card.items() if cid in present}
        regrouped = group_under_goals(order, serves, here)
        if regrouped == order:
            continue
        changed += 1
        for i, card_id in enumerate(regrouped):
            conn.execute(sa.text("update cards set sort_order = :i where id = :id"),
                         {"i": i, "id": card_id})
    return changed
