import uuid
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import pockets as pocket_svc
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


def _pocket_name(row: C24Row) -> str | None:
    """Имя копилки для Pocket-Umbuchung; None = неатрибуцировано.
    Пустая строка — сентинел «это вообще не перевод в копилку»."""
    if row.raw.get("Transaktionstyp") != "Pocket-Umbuchung":
        return ""
    m = (row.merchant or "").strip()
    if not m or m == (row.raw.get("Kontoname") or "").strip():
        return None
    return m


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


def _tx_values(acc: Account, row: C24Row, fp: str, cat_by_c24, other) -> dict:
    return {
        "account_id": acc.id, "amount_minor": row.amount_minor, "currency": acc.currency,
        "amount_base_minor": row.amount_minor,  # C24 = EUR = база; иные валюты CSV — не в срезе 1
        "occurred_at": _occurred_at(row),
        "booked_at": _booked_at(row),
        "merchant": row.merchant, "note": row.purpose,
        "category_id": (c := _category(row, cat_by_c24, other)) and c.id,
        "source": "csv_c24", "external_id": fp, "raw_payload": row.raw,
        "status": "confirmed",
    }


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
        item = {
            "booked": row.booked.isoformat(), "amount_minor": row.amount_minor,
            "merchant": row.merchant, "purpose": row.purpose,
            "c24_category": row.c24_category,
            "category_id": str(cat.id) if cat else None,
            "category_name": cat.name if cat else None,
            "duplicate": fp in existing,
        }
        pn = _pocket_name(row)
        if pn != "":
            item["kind"] = "transfer"
            item["pocket"] = pn
        out.append(item)
    return {"rows": out, "total": len(out),
            "duplicates": sum(r["duplicate"] for r in out), "unmapped": sorted(unmapped)}


@router.post("/commit")
async def commit(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, fps, cat_by_c24, other, _ = await _prepare(account_id, file, s)
    regular_rows, transfer_rows = [], []
    for r, fp in zip(rows, fps):
        (transfer_rows if _pocket_name(r) != "" else regular_rows).append((r, fp))

    values = [_tx_values(acc, r, fp, cat_by_c24, other) for r, fp in regular_rows]
    bulk_inserted = 0
    if values:
        stmt = pg_insert(Transaction).values(values).on_conflict_do_nothing(
            constraint="uq_tx_account_external").returning(Transaction.id)
        bulk_inserted = len((await s.execute(stmt)).all())

    transfer_inserted = 0
    for row, fp in transfer_rows:
        pn = _pocket_name(row)
        main_vals = _tx_values(acc, row, fp, cat_by_c24, other) | {"kind": "transfer"}
        res = await s.execute(pg_insert(Transaction).values(**main_vals)
                              .on_conflict_do_nothing(constraint="uq_tx_account_external")
                              .returning(Transaction.id))
        main_id = res.scalar()
        if main_id is None:
            continue                                  # дубль — зеркало уже есть
        transfer_inserted += 1
        pocket = await pocket_svc.get_or_create(s, acc.id, pn or pocket_svc.UNATTRIBUTED)
        mirror_vals = main_vals | {
            "account_id": pocket.id, "amount_minor": -main_vals["amount_minor"],
            "amount_base_minor": -main_vals["amount_base_minor"],
            "external_id": fp + ":mirror", "matched_transaction_id": main_id,
            "category_id": None,
        }
        mres = await s.execute(pg_insert(Transaction).values(**mirror_vals)
                               .on_conflict_do_nothing(constraint="uq_tx_account_external")
                               .returning(Transaction.id))
        mirror_id = mres.scalar()
        if mirror_id is not None:
            await s.execute(sa_update(Transaction).where(Transaction.id == main_id)
                            .values(matched_transaction_id=mirror_id))

    inserted = bulk_inserted + transfer_inserted
    await s.commit()
    return {"inserted": inserted, "skipped": len(rows) - inserted}
