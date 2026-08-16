"""Счёт «Наличные» — общий для импорта и для роли «снятие наличных»."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account

NAME = "Наличные"


async def find(s: AsyncSession) -> Account | None:
    """Тот же поиск, что и в get_or_create, но без создания — для проверок,
    которые не должны заводить счёт побочным эффектом."""
    accs = list(await s.scalars(select(Account).where(
        Account.name == NAME, Account.kind != "pocket")))
    return next((a for a in accs if a.kind == "cash"), accs[0] if accs else None)


async def get_or_create(s: AsyncSession) -> Account:
    """Ищем по имени без привязки к конкретному kind: seed заводит этот счёт с
    kind="cash", а фильтр kind="bank" его не находил и заводил второй одноимённый —
    снятия уходили в счёт-призрак. Копилки исключаем: одноимённая копилка живёт
    внутри банковского счёта и наличными не является."""
    acc = await find(s)
    if acc:
        return acc
    acc = Account(name=NAME, currency="EUR", kind="cash")
    s.add(acc)
    await s.flush()
    return acc
