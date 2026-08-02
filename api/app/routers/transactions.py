import uuid
from datetime import date, datetime, time, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import debts_service, fx
from app.db import get_session
from app.models import Account, Debt, Transaction
from app.schemas import LinkDebtIn, TxIn, TxOut, TxPatch

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=list[TxOut])
async def list_tx(
    s: AsyncSession = Depends(get_session),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    account_id: uuid.UUID | None = None,
) -> list[Transaction]:
    q = select(Transaction).order_by(Transaction.occurred_at.desc())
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
    await s.commit()
    await s.refresh(tx)
    return tx


@router.patch("/{tx_id}", response_model=TxOut)
async def patch_tx(
    tx_id: uuid.UUID, body: TxPatch, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    data = body.model_dump(exclude_unset=True)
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
    await s.commit()
    await s.refresh(tx)
    return tx


@router.delete("/{tx_id}", status_code=204)
async def delete_tx(tx_id: uuid.UUID, s: AsyncSession = Depends(get_session)) -> None:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    await s.delete(tx)
    await s.commit()


@router.post("/{tx_id}/link-debt", response_model=TxOut)
async def link_debt(
    tx_id: uuid.UUID, body: LinkDebtIn, s: AsyncSession = Depends(get_session)
) -> Transaction:
    tx = await s.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "операция не найдена")
    debt = await s.get(Debt, body.debt_id)
    if not debt:
        raise HTTPException(404, "долг не найден")
    if tx.currency != debt.currency:
        raise HTTPException(400, "валюта операции не совпадает с валютой долга")
    tx.kind, tx.debt_id = "debt", debt.id
    await debts_service.autoclose(s, debt)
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
        debt.status = "open"
    await s.commit()
    await s.refresh(tx)
    return tx
