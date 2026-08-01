import uuid
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.c24 import C24ParseError, C24Row, parse_c24_csv
from app.db import get_session
from app.dedupe import fingerprint
from app.models import Account, Category, Transaction

router = APIRouter(prefix="/imports/c24", tags=["imports"])


async def _prepare(account_id: uuid.UUID, file: UploadFile, s: AsyncSession):
    acc = await s.get(Account, account_id)
    if not acc:
        raise HTTPException(404, "счёт не найден")
    try:
        rows = parse_c24_csv(await file.read())
    except C24ParseError as e:
        raise HTTPException(422, str(e)) from e
    cats = list(await s.scalars(select(Category)))
    cat_by_c24 = {n.lower(): c for c in cats for n in c.c24_names}
    other = next((c for c in cats if c.name == "Прочее"), None)
    fps = [
        fingerprint(
            str(acc.id), r.booked.isoformat(), r.amount_minor, r.merchant, r.purpose,
            occurred=r.occurred.isoformat() if r.occurred else "",
        )
        for r in rows
    ]
    existing = set(
        await s.scalars(select(Transaction.external_id).where(
            Transaction.account_id == acc.id, Transaction.external_id.in_(fps)))
    )
    return acc, rows, fps, cat_by_c24, other, existing


def _category(row: C24Row, cat_by_c24, other):
    if row.c24_category and row.c24_category.lower() in cat_by_c24:
        return cat_by_c24[row.c24_category.lower()]
    return other


def _occurred_at(row: C24Row) -> datetime:
    """Реальный C24-экспорт несёт время покупки по карте (Karteneinsatz) — используем
    его, когда есть (отчёты §4 идут по occurred_at). Иначе (переводы, зачисления,
    комиссии — ~31% строк) откатываемся на дату проводки в полдень UTC.
    Karteneinsatz распарсен как наивное локальное время — помечаем его UTC при
    сохранении (в срезе 1 явного часового пояса в CSV нет)."""
    if row.occurred is not None:
        return row.occurred.replace(tzinfo=timezone.utc)
    return datetime.combine(row.booked, time(12, 0), timezone.utc)


def _booked_at(row: C24Row) -> datetime:
    return datetime.combine(row.booked, time(12, 0), timezone.utc)


@router.post("/preview")
async def preview(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, fps, cat_by_c24, other, existing = await _prepare(account_id, file, s)
    out, unmapped = [], set()
    for row, fp in zip(rows, fps):
        cat = _category(row, cat_by_c24, other)
        # unmapped — категории, которых нет в c24_names вообще. Явный маппинг
        # на «Прочее» (напр. Weitere Ausgaben) — осознанный выбор, не пробел.
        if row.c24_category and row.c24_category.lower() not in cat_by_c24:
            unmapped.add(row.c24_category)
        out.append({
            "booked": row.booked.isoformat(), "amount_minor": row.amount_minor,
            "merchant": row.merchant, "purpose": row.purpose,
            "c24_category": row.c24_category,
            "category_id": str(cat.id) if cat else None,
            "category_name": cat.name if cat else None,
            "duplicate": fp in existing,
        })
    return {"rows": out, "total": len(out),
            "duplicates": sum(r["duplicate"] for r in out), "unmapped": sorted(unmapped)}


@router.post("/commit")
async def commit(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, fps, cat_by_c24, other, _ = await _prepare(account_id, file, s)
    values = [{
        "account_id": acc.id, "amount_minor": r.amount_minor, "currency": acc.currency,
        "amount_base_minor": r.amount_minor,  # C24 = EUR = база; иные валюты CSV — не в срезе 1
        "occurred_at": _occurred_at(r),
        "booked_at": _booked_at(r),
        "merchant": r.merchant, "note": r.purpose,
        "category_id": (c := _category(r, cat_by_c24, other)) and c.id,
        "source": "csv_c24", "external_id": fp, "raw_payload": r.raw,
        "status": "confirmed",
    } for r, fp in zip(rows, fps)]
    stmt = pg_insert(Transaction).values(values).on_conflict_do_nothing(
        constraint="uq_tx_account_external").returning(Transaction.id)
    inserted = len((await s.execute(stmt)).all())
    await s.commit()
    return {"inserted": inserted, "skipped": len(values) - inserted}
