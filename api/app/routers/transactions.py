import re
import uuid
from datetime import date, datetime, time, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cash as cash_svc
from app import debts_service, fx, goals_autoclose, tx_roles
from app.db import get_session
from app.models import Account, Debt, Transaction
from app.pockets import UNATTRIBUTED
from app.schemas import AttributeIn, LinkDebtIn, TxIn, TxOut, TxPatch, TxRoleIn

router = APIRouter(prefix="/transactions", tags=["transactions"])

_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _next_month(d: date) -> date:
    return date(d.year + 1, 1, 1) if d.month == 12 else date(d.year, d.month + 1, 1)


def _month_range(month: str) -> tuple[datetime, datetime]:
    """`YYYY-MM` → границы месяца в UTC `[начало, следующее начало)`."""
    m = _MONTH_RE.match(month)
    if not m:
        raise HTTPException(422, f"некорректный month: {month!r}")
    year, mo = int(m.group(1)), int(m.group(2))
    try:
        start = date(year, mo, 1)
    except ValueError as e:
        raise HTTPException(422, f"некорректный month: {month!r}") from e
    return (
        datetime.combine(start, time.min, timezone.utc),
        datetime.combine(_next_month(start), time.min, timezone.utc),
    )


@router.get("", response_model=list[TxOut])
async def list_tx(
    s: AsyncSession = Depends(get_session),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    account_id: uuid.UUID | None = None,
    month: str | None = None,
) -> list[Transaction]:
    q = select(Transaction).order_by(Transaction.occurred_at.desc())
    if month is not None:
        m_start, m_end = _month_range(month)
        q = q.where(Transaction.occurred_at >= m_start, Transaction.occurred_at < m_end)
    if from_ is not None:
        q = q.where(Transaction.occurred_at >= datetime.combine(from_, time.min, timezone.utc))
    if to is not None:
        q = q.where(Transaction.occurred_at <= datetime.combine(to, time.max, timezone.utc))
    if account_id is not None:
        q = q.where(Transaction.account_id == account_id)
    return list(await s.scalars(q))


@router.post("", response_model=TxOut, status_code=201)
async def create_tx(body: TxIn, s: AsyncSession = Depends(get_session)) -> Transaction:
    acc = await s.get(Account, body.account_id)
    if not acc:
        raise HTTPException(404, "счёт не найден")
    try:
        base, rate = await fx.to_eur_minor(body.amount_minor, acc.currency, body.occurred_at.date())
    except fx.FxUnavailable as e:
        raise HTTPException(503, f"курс недоступен: {e}") from e
    tx = Transaction(
        account_id=acc.id, amount_minor=body.amount_minor, currency=acc.currency,
        amount_base_minor=base, fx_rate=rate, occurred_at=body.occurred_at,
        merchant=body.merchant, note=body.note, category_id=body.category_id,
        source="manual",
    )
    s.add(tx)
    await goals_autoclose.close_funded(s)
    await s.commit()
    await s.refresh(tx)
    return tx


@router.get("/unattributed", response_model=list[TxOut])
async def list_unattributed(s: AsyncSession = Depends(get_session)) -> list[Transaction]:
    q = (
        select(Transaction)
        .join(Account, Account.id == Transaction.account_id)
        .where(Account.kind == "pocket", Account.name == UNATTRIBUTED)
        .order_by(Transaction.occurred_at.desc())
    )
    return list(await s.scalars(q))


@router.patch("/{tx_id}", response_model=TxOut)
async def patch_tx(
    tx_id: uuid.UUID, body: TxPatch, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    data = body.model_dump(exclude_unset=True)
    if tx.kind == "compensation" and set(data) - {"note"}:
        raise HTTPException(400, "категорию компенсации ведёт трата-якорь")
    if tx.kind != "regular" and set(data) - {"category_id", "note"}:
        raise HTTPException(400, "переводы и долговые операции правятся только своими сценариями")
    for k, v in data.items():
        # Явный null очищаем только там, где колонка nullable: category_id — сброс
        # категории. Для остальных полей null означает «не трогать», иначе NOT NULL
        # колонка падает IntegrityError'ом с непереведённым текстом Postgres.
        if v is None and k != "category_id":
            continue
        setattr(tx, k, v)
    if data.get("amount_minor") is not None:  # база — по сохранённому курсу, история неизменна
        tx.amount_base_minor = int(
            (Decimal(tx.amount_minor) / tx.fx_rate).quantize(Decimal(1), ROUND_HALF_UP)
        )
    await goals_autoclose.close_funded(s)
    await s.commit()
    await s.refresh(tx)
    return tx


@router.delete("/{tx_id}", status_code=204)
async def delete_tx(tx_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    debt_id = tx.debt_id
    pair = None
    if tx.matched_transaction_id:
        pair = await s.get(Transaction, tx.matched_transaction_id)
        if pair:
            pair.matched_transaction_id = None
        tx.matched_transaction_id = None
        # Рвём ссылки и сбрасываем их в БД ДО удаления — иначе self-FK
        # (matched_transaction_id -> transactions.id) не даст удалить строку,
        # на которую всё ещё ссылается парная нога (SQLAlchemy не шлёт UPDATE
        # для объекта, помеченного на удаление в этом же flush).
        await s.flush()
    if pair:
        await s.delete(pair)
    await s.delete(tx)
    if debt_id:
        # Удаление закрывающей операции могло вернуть долг в «открытый» —
        # без пересчёта долг оставался бы ложно закрытым (расхождение с repaid).
        await s.flush()
        debt = await s.get(Debt, debt_id)
        if debt and debt.status == "closed" and await debts_service.repaid(s, debt) < debt.amount_minor:
            debt.status = "open"
    await goals_autoclose.close_funded(s)
    await s.commit()


@router.post("/{tx_id}/attribute", response_model=TxOut)
async def attribute(
    tx_id: uuid.UUID, body: AttributeIn, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    source = await s.get(Account, tx.account_id)
    if not source or source.kind != "pocket" or source.name != UNATTRIBUTED:
        raise HTTPException(400, "операция не стоит в очереди атрибуции")
    pocket = await s.get(Account, body.pocket_id)
    if not pocket or pocket.kind != "pocket" or pocket.parent_account_id != source.parent_account_id:
        raise HTTPException(400, "целевая копилка должна принадлежать тому же счёту")
    tx.account_id = pocket.id
    await goals_autoclose.close_funded(s)
    await s.commit()
    await s.refresh(tx)
    return tx


@router.post("/{tx_id}/link-debt", response_model=TxOut)
async def link_debt(
    tx_id: uuid.UUID, body: LinkDebtIn, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    if tx.kind not in ("regular", "debt"):
        raise HTTPException(400, "к долгу можно привязать только обычную операцию")
    debt = await s.get(Debt, body.debt_id)
    if not debt:
        raise HTTPException(404, "долг не найден")
    if tx.currency != debt.currency:
        raise HTTPException(400, "валюта операции не совпадает с валютой долга")
    prev_debt_id = tx.debt_id
    tx.kind, tx.debt_id = "debt", debt.id
    await debts_service.autoclose(s, debt)
    if prev_debt_id and prev_debt_id != debt.id:
        # Перепривязка: прежний долг лишился этой операции — если она была
        # частью его закрытия, он должен вернуться в «открытый».
        prev = await s.get(Debt, prev_debt_id)
        if prev and prev.status == "closed" and await debts_service.repaid(s, prev) < prev.amount_minor:
            prev.status = "open"
    await s.commit()
    await s.refresh(tx)
    return tx


@router.post("/{tx_id}/unlink-debt", response_model=TxOut)
async def unlink_debt(tx_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx or not tx.debt_id:
        raise HTTPException(404, "операция не привязана к долгу")
    debt = await s.get(Debt, tx.debt_id)
    tx.kind, tx.debt_id = "regular", None
    if debt:
        # Статус долга — производная от суммы привязанных операций: отвязка
        # одной из нескольких погашающих операций может оставить долг
        # покрытым (repaid >= amount) — тогда он должен остаться закрытым.
        await s.flush()
        if await debts_service.repaid(s, debt) < debt.amount_minor:
            debt.status = "open"
    await s.commit()
    await s.refresh(tx)
    return tx


async def _clear_role(s: AsyncSession, tx: Transaction) -> None:
    """Возврат операции в regular. Парную запись удаляем только если она лежит на
    счёте «Наличные» — иначе можно снести ногу обычного перевода между счетами."""
    if tx.matched_transaction_id:
        pair = await s.get(Transaction, tx.matched_transaction_id)
        cash = await cash_svc.find(s)
        if pair and cash and pair.account_id == cash.id:
            pair.matched_transaction_id = None
            tx.matched_transaction_id = None
            await s.flush()
            await s.delete(pair)
    tx.kind, tx.debt_id, tx.is_debt_issue = "regular", None, False
    tx.offsets_transaction_id = None


async def _guard_role_target(s: AsyncSession, tx: Transaction) -> None:
    """Операции, которых роль не касается: возврат по долгу (сценарий
    link-debt/unlink-debt, не роли) и парная нога на счёте «Наличные» саму себя
    ролью не помечают — иначе рвётся синхронизация с банковской стороной."""
    if tx.debt_id and not tx.is_debt_issue:
        raise HTTPException(
            400, "операция привязана к долгу как возврат — снимите привязку на странице Долгов")
    cash = await cash_svc.find(s)
    if cash and tx.account_id == cash.id:
        raise HTTPException(400, "роль ставится на банковской операции, а не на её паре в наличных")


@router.post("/{tx_id}/role", response_model=TxOut)
async def set_role(
    tx_id: uuid.UUID, body: TxRoleIn, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    await _guard_role_target(s, tx)
    if body.role not in tx_roles.ROLES:
        raise HTTPException(400, "неизвестная роль операции")

    if body.role == "compensation":
        if not body.offsets_transaction_id:
            raise HTTPException(400, "нужна трата, которую гасит компенсация")
        anchor = await s.get(Transaction, body.offsets_transaction_id)
        if not anchor:
            raise HTTPException(404, "трата-якорь не найдена")
        err = tx_roles.check_compensation(
            same_tx=anchor.id == tx.id, anchor_kind=anchor.kind,
            anchor_amount_minor=anchor.amount_minor, amount_minor=tx.amount_minor,
            anchor_currency=anchor.currency, currency=tx.currency)
        if err:
            raise HTTPException(400, err)
        await _clear_role(s, tx)
        tx.kind = "compensation"
        tx.offsets_transaction_id = anchor.id
        # Категорию копируем с якоря: компенсация должна вычитаться ровно оттуда,
        # куда легла трата, и переживать удаление якоря.
        tx.category_id = anchor.category_id

    elif body.role == "debt_issue":
        if not body.debt_id:
            raise HTTPException(400, "нужен долг")
        debt = await s.get(Debt, body.debt_id)
        if not debt:
            raise HTTPException(404, "долг не найден")
        err = tx_roles.check_debt_issue(
            direction=debt.direction, amount_minor=tx.amount_minor,
            currency=tx.currency, debt_currency=debt.currency)
        if err:
            raise HTTPException(400, err)
        await _clear_role(s, tx)
        tx.kind, tx.debt_id, tx.is_debt_issue = "debt", debt.id, True

    else:  # cash
        err = tx_roles.check_cash(amount_minor=tx.amount_minor)
        if err:
            raise HTTPException(400, err)
        acc = await cash_svc.get_or_create(s)
        if tx.currency != acc.currency:
            raise HTTPException(400, "снятие наличных поддержано только для счетов в валюте наличных")
        await _clear_role(s, tx)
        pair = Transaction(
            account_id=acc.id, amount_minor=-tx.amount_minor, currency=acc.currency,
            amount_base_minor=-tx.amount_base_minor, occurred_at=tx.occurred_at,
            booked_at=tx.booked_at, merchant="Снятие C24", note=tx.merchant,
            source="manual", status="confirmed", kind="transfer")
        s.add(pair)
        await s.flush()
        tx.kind = "transfer"
        tx.matched_transaction_id = pair.id
        pair.matched_transaction_id = tx.id

    await goals_autoclose.close_funded(s)
    await s.commit()
    await s.refresh(tx)
    return tx


@router.delete("/{tx_id}/role", response_model=TxOut)
async def unset_role(
    tx_id: uuid.UUID, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    await _guard_role_target(s, tx)
    if tx_roles.role_of(kind=tx.kind, is_debt_issue=tx.is_debt_issue,
                        has_pair=tx.matched_transaction_id is not None) is None:
        raise HTTPException(400, "у этой операции нет роли, которую можно снять")
    await _clear_role(s, tx)
    await goals_autoclose.close_funded(s)
    await s.commit()
    await s.refresh(tx)
    return tx
