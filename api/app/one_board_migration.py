"""Переезд на одну доску: цели становятся карточками, подзадачи — чек-листами.

Функция, а не тело alembic-ревизии, по той же причине, что и inbox_migration:
перенос живых данных стоит уметь прогнать тестом, а не надеяться, что миграция
когда-нибудь отработает верно.

Работает на Core SQL и синхронном соединении — ровно в том виде, в каком её
получает alembic через op.get_bind().

Читает две колонки, которые сама же и удаляет: `cards.parent_card_id` и
`boards.goal_id`. Поэтому функция сначала проверяет, что переезд ещё не
состоялся, и на второй вызов ничего не делает.
"""
import uuid

import sqlalchemy as sa
from sqlalchemy.engine import Connection

SUBTASK_CHECKLIST = "Подзадачи"
INBOX_NAME = "Входящие"


def _has_column(conn: Connection, table: str, column: str) -> bool:
    return conn.execute(sa.text(
        "select 1 from information_schema.columns"
        " where table_name = :t and column_name = :c"),
        {"t": table, "c": column}).first() is not None


def _first_working_column(conn: Connection, board_id) -> uuid.UUID | None:
    row = conn.execute(sa.text(
        "select id from board_columns"
        " where board_id = :b and archived_at is null and is_done = false"
        " order by sort_order limit 1"), {"b": board_id}).first()
    return row[0] if row else None


def _fallback_column(conn: Connection) -> uuid.UUID | None:
    """Куда класть цель, у которой не было своей доски: «Входящие», а если и
    их нет — первая рабочая колонка любой доски."""
    row = conn.execute(sa.text(
        "select bc.id from board_columns bc join boards b on b.id = bc.board_id"
        " where b.name = :n and bc.archived_at is null and bc.is_done = false"
        " order by bc.sort_order limit 1"), {"n": INBOX_NAME}).first()
    if row:
        return row[0]
    row = conn.execute(sa.text(
        "select id from board_columns where archived_at is null and is_done = false"
        " order by sort_order limit 1")).first()
    return row[0] if row else None


def _next_sort_order(conn: Connection, column_id) -> int:
    row = conn.execute(sa.text(
        "select coalesce(max(sort_order) + 1, 0) from cards where column_id = :c"),
        {"c": column_id}).first()
    return int(row[0])


def _goals_to_cards(conn: Connection) -> None:
    """Каждой цели — своя карточка на её бывшей доске."""
    goals = conn.execute(sa.text(
        "select id, title, note, due_date, start_date from goals where card_id is null"
    )).all()
    for goal_id, title, note, due_date, start_date in goals:
        board = conn.execute(sa.text(
            "select id from boards where goal_id = :g and archived_at is null"
            " order by sort_order, created_at limit 1"), {"g": goal_id}).first()
        column_id = _first_working_column(conn, board[0]) if board else None
        if column_id is None:
            column_id = _fallback_column(conn)
        if column_id is None:
            # Досок нет вовсе — класть цель некуда. Молча пропускаем: пустая
            # база не повод ронять миграцию.
            continue
        card_id = uuid.uuid4()
        conn.execute(sa.text(
            "insert into cards (id, column_id, title, description, priority,"
            " due_date, start_date, sort_order)"
            " values (:id, :col, :title, :note, 'none', :due, :start, :order)"),
            {"id": card_id, "col": column_id, "title": title, "note": note or "",
             "due": due_date, "start": start_date,
             "order": _next_sort_order(conn, column_id)})
        conn.execute(sa.text("update goals set card_id = :c where id = :g"),
                     {"c": card_id, "g": goal_id})


def _tasks_to_goals(conn: Connection) -> None:
    """Карточки с досок, принадлежавших цели, начинают служить этой цели.

    Это единственный способ сохранить связь: цепочка карточка → колонка →
    доска → цель после переезда исчезает.
    """
    conn.execute(sa.text(
        "update cards set goal_id = b.goal_id"
        " from board_columns bc join boards b on b.id = bc.board_id"
        " where cards.column_id = bc.id and b.goal_id is not null"
        "   and cards.goal_id is null"
        "   and cards.id not in (select card_id from goals where card_id is not null)"))


def _subtasks_to_checklists(conn: Connection) -> None:
    """Подзадачи каждой карточки — в чек-лист «Подзадачи».

    Пустой чек-лист на карточке без подзадач не заводим: это был бы мусор на
    каждой карточке доски.
    """
    parents = conn.execute(sa.text(
        "select distinct parent_card_id from cards where parent_card_id is not null"
    )).all()
    for (parent_id,) in parents:
        checklist_id = uuid.uuid4()
        conn.execute(sa.text(
            "insert into card_checklists (id, card_id, name, sort_order)"
            " values (:id, :card, :name, 0)"),
            {"id": checklist_id, "card": parent_id, "name": SUBTASK_CHECKLIST})
        subs = conn.execute(sa.text(
            "select title, done, done_at, sort_order from cards"
            " where parent_card_id = :p order by sort_order, created_at"),
            {"p": parent_id}).all()
        for order, (title, done, done_at, _) in enumerate(subs):
            conn.execute(sa.text(
                "insert into checklist_items (id, checklist_id, text, done, done_at,"
                " sort_order) values (:id, :cl, :t, :d, :da, :o)"),
                {"id": uuid.uuid4(), "cl": checklist_id, "t": title, "d": done,
                 "da": done_at, "o": order})
    conn.execute(sa.text("delete from cards where parent_card_id is not null"))


def _drop_legacy(conn: Connection) -> None:
    """Снести то, на чём держалась иерархия «цель → доска → колонка → карточка»."""
    conn.execute(sa.text(
        "alter table cards drop constraint if exists ck_card_column_xor_parent"))
    conn.execute(sa.text("alter table cards drop column if exists parent_card_id"))
    conn.execute(sa.text("alter table cards alter column column_id set not null"))
    conn.execute(sa.text("alter table boards drop column if exists goal_id"))


def migrate_to_one_board(conn: Connection) -> None:
    """Полный переезд. Повторный вызов ничего не делает."""
    if not _has_column(conn, "boards", "goal_id"):
        return
    _goals_to_cards(conn)
    _tasks_to_goals(conn)
    if _has_column(conn, "cards", "parent_card_id"):
        _subtasks_to_checklists(conn)
    _drop_legacy(conn)
