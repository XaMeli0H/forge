"""Цель закрывается сама, когда деньги на неё накоплены.

Накопленное у финансовой цели — величина производная: привязана копилка,
значит это её живой баланс, и никакого «внести прогресс» руками нет. Значит и
момент достижения приложение обязано заметить само — иначе цель, на которую
уже собрано, продолжала бы висеть активной до ручного «Готово».

Зовётся после каждой записи, меняющей баланс (см. вызовы в routers), тем же
приёмом, что debts_service.autoclose у долгов.

Проверяет все цели разом, а не только связанные с изменённым счётом: разница
в одном запросе, зато пропущенный вызов в редком сценарии откладывает
закрытие до следующего движения денег, а не отменяет его совсем.

Закрытие одностороннее — обратно в active функция не переводит никогда.
Накопленное тратится на саму покупку, и цель, открывающаяся от списания,
осталась бы недостигнутой навсегда.
"""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.goals_calc import reached
from app.models import Goal, Transaction


async def close_funded(s: AsyncSession) -> int:
    """Закрыть достигнутые цели. Возвращает число закрытых — для тестов и логов.

    Коммит остаётся за вызывающим: закрытие цели принадлежит той же транзакции,
    что и операция, которая его вызвала.
    """
    goals = list(await s.scalars(
        select(Goal).where(Goal.status == "active",
                           Goal.target_minor.is_not(None),
                           Goal.archived_at.is_(None))))
    if not goals:
        return 0

    balances = await _pocket_balances(s, {g.pocket_id for g in goals if g.pocket_id})
    closed = 0
    for g in goals:
        # Копилка без единой операции в выдачу не попадает — это ноль, а не
        # повод пропустить цель.
        saved = balances.get(g.pocket_id, 0) if g.pocket_id else g.saved_minor
        if reached(g.target_minor, saved):
            g.status = "done"
            closed += 1
    return closed


async def _pocket_balances(s: AsyncSession, ids: set) -> dict:
    if not ids:
        return {}
    rows = (await s.execute(
        select(Transaction.account_id, func.coalesce(func.sum(Transaction.amount_minor), 0))
        .where(Transaction.account_id.in_(ids))
        .group_by(Transaction.account_id))).all()
    return {r[0]: int(r[1]) for r in rows}
