import uuid
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import debts_service as svc
from app import goals_autoclose
from app import fx
from app.db import get_session
from app.models import Account, Debt, Transaction
from app.schemas import DebtIn, DebtOut, DebtPatch, TxOut

router = APIRouter(prefix="/debts", tags=["debts"])

# Практическая транслитерация: имена контрагентов часто вводятся кириллицей,
# а в выписках банков (переводы, карточные платежи) — уже латиницей.
_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def _translit(word: str) -> str:
    return "".join(_TRANSLIT.get(ch, ch) for ch in word)


async def _account_name(s: AsyncSession, account_id: uuid.UUID | None) -> str | None:
    if account_id is None:
        return None
    return await s.scalar(select(Account.name).where(Account.id == account_id))


def _out(d: Debt, repaid: int, account_name: str | None) -> dict:
    # Закрытый долг, под которым нет погашений на всю сумму, закрыли руками:
    # вопрос снят, откуда пришли деньги — приложение не выясняет. Показываем
    # его погашенным, иначе карточка спорит сама с собой — «закрыт» при пустой
    # полосе. Переплату не срезаем: max, а не подстановка суммы долга.
    closed = d.status == "closed"
    return {"id": str(d.id), "direction": d.direction, "counterparty": d.counterparty,
            "amount_minor": d.amount_minor, "currency": d.currency,
            "issued_at": d.issued_at.isoformat(),
            "due_date": d.due_date.isoformat() if d.due_date else None,
            "status": d.status, "note": d.note,
            "repaid_minor": max(repaid, d.amount_minor) if closed else repaid,
            "closed_manually": closed and repaid < d.amount_minor,
            "account_id": str(d.account_id) if d.account_id else None,
            "account_name": account_name}


async def _out_with_account(s: AsyncSession, d: Debt, repaid: int) -> dict:
    return _out(d, repaid, await _account_name(s, d.account_id))


@router.get("", response_model=list[DebtOut])
async def list_debts(status: str | None = None, s: AsyncSession = Depends(get_session)):
    q = select(Debt)
    if status:
        q = q.where(Debt.status == status)
    debts = list(await s.scalars(q))
    debts.sort(key=lambda d: (d.status != "open", d.due_date is None, d.due_date or date.max))
    return [_out(d, await svc.repaid(s, d), await _account_name(s, d.account_id)) for d in debts]


@router.post("", response_model=DebtOut, status_code=201)
async def create_debt(body: DebtIn, s: AsyncSession = Depends(get_session)):
    if body.direction not in ("lent", "borrowed"):
        raise HTTPException(400, "направление: lent или borrowed")
    if body.amount_minor <= 0:
        raise HTTPException(400, "сумма долга должна быть положительной")
    data = body.model_dump()
    account = None
    if data.get("account_id"):
        account = await s.get(Account, data["account_id"])
        if not account:
            raise HTTPException(404, "счёт не найден")
        data["currency"] = account.currency          # валюта ← счёт
    d = Debt(**data)
    s.add(d)
    await s.flush()
    if account:
        signed = -d.amount_minor if d.direction == "lent" else d.amount_minor
        try:
            base, rate = await fx.to_eur_minor(signed, account.currency, d.issued_at)
        except fx.FxUnavailable as e:
            raise HTTPException(503, f"курс недоступен: {e}") from e
        s.add(Transaction(
            account_id=account.id, amount_minor=signed, currency=account.currency,
            amount_base_minor=base, fx_rate=rate,
            occurred_at=datetime.combine(d.issued_at, time(12, 0), timezone.utc),
            merchant=d.counterparty, source="manual", kind="debt",
            debt_id=d.id, is_debt_issue=True))
    await goals_autoclose.close_funded(s)
    await s.commit()
    return await _out_with_account(s, d, 0)


@router.delete("/{debt_id}", status_code=204)
async def delete_debt(debt_id: uuid.UUID, s: AsyncSession = Depends(get_session)):
    d = await s.get(Debt, debt_id)
    if not d:
        raise HTTPException(404, "долг не найден")
    issues = list(await s.scalars(select(Transaction).where(
        Transaction.debt_id == debt_id, Transaction.is_debt_issue.is_(True))))
    returns = list(await s.scalars(select(Transaction).where(
        Transaction.debt_id == debt_id, Transaction.is_debt_issue.is_(False))))
    for r in returns:
        r.kind, r.debt_id = "regular", None
    for issue in issues:
        # Флаг is_debt_issue стоит и на синтетической операции, которую породил сам
        # долг, и на настоящей строке выписки, помеченной ролью «выдача долга».
        # Удалять можно только первую: удаление второй унесло бы банковскую строку
        # и молча подняло бы баланс счёта. Настоящую операцию просто расшиваем.
        if issue.source == "manual" and issue.external_id is None:
            issue.debt_id = None
            await s.flush()
            await s.delete(issue)
        else:
            issue.kind, issue.debt_id, issue.is_debt_issue = "regular", None, False
    await s.delete(d)
    await s.commit()


@router.patch("/{debt_id}", response_model=DebtOut)
async def patch_debt(debt_id: uuid.UUID, body: DebtPatch, s: AsyncSession = Depends(get_session)):
    d = await s.get(Debt, debt_id)
    if not d:
        raise HTTPException(404, "долг не найден")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    await s.commit()
    return _out(d, await svc.repaid(s, d), await _account_name(s, d.account_id))


@router.post("/{debt_id}/close", response_model=DebtOut)
async def close_debt(debt_id: uuid.UUID, s: AsyncSession = Depends(get_session)):
    d = await s.get(Debt, debt_id)
    if not d:
        raise HTTPException(404, "долг не найден")
    d.status = "closed"
    await s.commit()
    return _out(d, await svc.repaid(s, d), await _account_name(s, d.account_id))


@router.post("/{debt_id}/reopen", response_model=DebtOut)
async def reopen_debt(debt_id: uuid.UUID, s: AsyncSession = Depends(get_session)):
    d = await s.get(Debt, debt_id)
    if not d:
        raise HTTPException(404, "долг не найден")
    d.status = "open"
    await s.commit()
    return _out(d, await svc.repaid(s, d), await _account_name(s, d.account_id))


@router.get("/suggestions")
async def suggestions(s: AsyncSession = Depends(get_session)):
    debts = list(await s.scalars(select(Debt).where(Debt.status == "open")))
    out = []
    for d in debts:
        words = [w for w in d.counterparty.lower().split() if len(w) >= 4]
        if not words:
            continue
        candidates = words + [_translit(w) for w in words]
        sign = Transaction.amount_minor > 0 if d.direction == "lent" else Transaction.amount_minor < 0
        cands = await s.scalars(select(Transaction).where(
            Transaction.kind == "regular", Transaction.debt_id.is_(None),
            Transaction.currency == d.currency, sign))
        for t in cands:
            ml = t.merchant.lower()
            if any(w in ml for w in candidates):
                out.append({"transaction": TxOut.model_validate(t).model_dump(mode="json"),
                            "debt_id": str(d.id), "counterparty": d.counterparty})
    return out
