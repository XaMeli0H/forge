"""Перенос старых «Задач» в доску «Входящие».

Функция, а не тело alembic-ревизии, по одной причине: перенос живых данных
стоит уметь прогнать тестом. Ревизия 0012 просто её вызывает.

Работает на Core SQL и синхронном соединении — ровно в том виде, в каком её
получает alembic через op.get_bind(). Из тестов её зовут через
`await (await session.connection()).run_sync(...)`.
"""
import uuid

import sqlalchemy as sa
from sqlalchemy.engine import Connection

INBOX_NAME = "Входящие"
INBOX_COLUMNS = (("Надо", False), ("В работе", False), ("Готово", True))


def migrate_tasks_to_inbox(conn: Connection) -> int:
    """Создать «Входящие» и перенести туда задачи. Возвращает число карточек.

    Идемпотентно по факту существования доски: повторный вызов ничего не
    делает. Различать «эту задачу уже переносили» по каждой строке смысла нет —
    перенос разовый, а доска либо есть, либо её нет.
    """
    # Про goal_id тут больше не спрашиваем: ревизия 0015 эту колонку удаляет,
    # а на существующих базах 0012 давно отработала. Для новой установки
    # поведение то же — доска «Входящие» и так одна.
    existing = conn.execute(
        sa.text("select id from boards where name = :name"),
        {"name": INBOX_NAME},
    ).first()
    if existing is not None:
        return 0

    board_id = uuid.uuid4()
    conn.execute(
        sa.text("insert into boards (id, name, sort_order) values (:id, :name, 0)"),
        {"id": board_id, "name": INBOX_NAME},
    )

    column_ids = []
    for i, (name, is_done) in enumerate(INBOX_COLUMNS):
        column_id = uuid.uuid4()
        column_ids.append(column_id)
        conn.execute(
            sa.text("insert into board_columns (id, board_id, name, color, sort_order, is_done)"
                    " values (:id, :board_id, :name, '', :sort_order, :is_done)"),
            {"id": column_id, "board_id": board_id, "name": name,
             "sort_order": i, "is_done": is_done},
        )

    todo_column, done_column = column_ids[0], column_ids[-1]
    tasks = conn.execute(sa.text(
        "select title, done, due_date, note, created_at, done_at"
        " from tasks order by created_at, title"
    )).all()

    # Порядок ведётся отдельно для каждой колонки: sort_order — позиция внутри
    # колонки, а не сквозной номер по всей доске.
    next_order = {todo_column: 0, done_column: 0}
    for title, done, due_date, note, created_at, done_at in tasks:
        column_id = done_column if done else todo_column
        conn.execute(
            sa.text(
                "insert into cards (id, column_id, title, description, priority, due_date,"
                " done, done_at, sort_order, created_at, updated_at)"
                " values (:id, :column_id, :title, :description, 'none', :due_date,"
                " :done, :done_at, :sort_order, :created_at, :created_at)"),
            {"id": uuid.uuid4(), "column_id": column_id, "title": title,
             "description": note or "", "due_date": due_date, "done": done,
             "done_at": done_at, "sort_order": next_order[column_id],
             "created_at": created_at},
        )
        next_order[column_id] += 1

    return len(tasks)
