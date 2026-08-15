import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Task
from app.schemas import TaskIn, TaskOut, TaskPatch
from app.tasks_calc import is_overdue

router = APIRouter(prefix="/tasks", tags=["tasks"])

# Обнулить через PATCH можно только срок; null в остальных полях — «не трогать».
_NULLABLE = {"due_date"}


def _out(t: Task, today: date) -> dict:
    return {
        "id": t.id, "title": t.title, "done": t.done, "due_date": t.due_date,
        "note": t.note, "done_at": t.done_at,
        "overdue": is_overdue(t.due_date, t.done, today),
    }


@router.get("", response_model=list[TaskOut])
async def list_tasks(s: AsyncSession = Depends(get_session)) -> list[dict]:
    # Открытые выше выполненных, внутри — по близости срока (бессрочные в хвосте),
    # затем свежие раньше старых.
    rows = list(await s.scalars(select(Task).order_by(
        Task.done, Task.due_date.nulls_last(), Task.created_at.desc())))
    today = date.today()
    return [_out(t, today) for t in rows]


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(body: TaskIn, s: AsyncSession = Depends(get_session)) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "название задачи не может быть пустым")
    t = Task(title=title, due_date=body.due_date, note=body.note)
    s.add(t)
    await s.commit()
    await s.refresh(t)
    return _out(t, date.today())


@router.patch("/{task_id}", response_model=TaskOut)
async def patch_task(task_id: uuid.UUID, body: TaskPatch, s: AsyncSession = Depends(get_session)) -> dict:
    t = await s.get(Task, task_id)
    if not t:
        raise HTTPException(404, "задача не найдена")
    data = {k: v for k, v in body.model_dump(exclude_unset=True).items()
            if v is not None or k in _NULLABLE}
    if "title" in data:
        data["title"] = data["title"].strip()
        if not data["title"]:
            raise HTTPException(400, "название задачи не может быть пустым")
    if "done" in data:
        # Время выполнения ведёт сервер: сняли галочку — стираем отметку.
        data["done_at"] = datetime.now(timezone.utc) if data["done"] else None
    for k, v in data.items():
        setattr(t, k, v)
    await s.commit()
    return _out(t, date.today())


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    t = await s.get(Task, task_id)
    if not t:
        raise HTTPException(404, "задача не найдена")
    await s.delete(t)
    await s.commit()
