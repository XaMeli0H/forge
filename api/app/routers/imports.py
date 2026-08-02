import uuid
from collections import Counter
from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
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
    return acc, rows, cat_by_c24, other


def _category(row: C24Row, cat_by_c24, other):
    if row.c24_category and row.c24_category.lower() in cat_by_c24:
        return cat_by_c24[row.c24_category.lower()]
    return other


def _kontoname(row: C24Row) -> str:
    return (row.raw.get("Kontoname") or "").strip()


def _main_kontoname(rows: list[C24Row]) -> str:
    """Экспорт C24 мультисчётный: Kontoname меняется построчно (главный счёт и
    копилки вперемешку), пары переводов присутствуют обеими сторонами. Основной
    счёт файла — мажоритарный Kontoname; его строки ложатся на выбранный счёт,
    остальные — на одноимённые копилки."""
    counts = Counter(_kontoname(r) for r in rows)
    return counts.most_common(1)[0][0] if counts else ""


def _kind(row: C24Row) -> str:
    return "transfer" if row.raw.get("Transaktionstyp") == "Pocket-Umbuchung" else "regular"


def _fp(target_id: uuid.UUID, row: C24Row) -> str:
    """Отпечаток считается с id ЦЕЛЕВОГО счёта строки (копилочные — с id копилки)."""
    return fingerprint(
        str(target_id), row.booked.isoformat(), row.amount_minor, row.merchant, row.purpose,
        occurred=row.occurred.isoformat() if row.occurred else "",
    )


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


def _tx_values(target: Account, row: C24Row, fp: str, cat_by_c24, other) -> dict:
    return {
        "account_id": target.id, "amount_minor": row.amount_minor, "currency": target.currency,
        "amount_base_minor": row.amount_minor,  # C24 = EUR = база; иные валюты CSV — не в срезе 1
        "occurred_at": _occurred_at(row),
        "booked_at": _booked_at(row),
        "merchant": row.merchant, "note": row.purpose,
        "category_id": (c := _category(row, cat_by_c24, other)) and c.id,
        "source": "csv_c24", "external_id": fp, "raw_payload": row.raw,
        "status": "confirmed", "kind": _kind(row),
    }


@router.post("/preview")
async def preview(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, cat_by_c24, other = await _prepare(account_id, file, s)
    main = _main_kontoname(rows)
    pocket_names = {_kontoname(r) for r in rows} - {main, ""}
    pockets_by_name: dict[str, Account] = {}
    if pocket_names:
        found = await s.scalars(select(Account).where(
            Account.kind == "pocket", Account.parent_account_id == acc.id,
            Account.name.in_(pocket_names)))
        pockets_by_name = {p.name: p for p in found}
    # (row, имя копилки-цели | None, fp | None): пока копилка не создана, fp не
    # посчитать — но и дубликатов на несуществующей копилке быть не может.
    routed: list[tuple[C24Row, str | None, str | None]] = []
    for row in rows:
        kn = _kontoname(row)
        if kn == main or not kn:
            routed.append((row, None, _fp(acc.id, row)))
        else:
            p = pockets_by_name.get(kn)
            routed.append((row, kn, _fp(p.id, row) if p else None))
    fps = [fp for _, _, fp in routed if fp]
    target_ids = [acc.id] + [p.id for p in pockets_by_name.values()]
    existing = set(await s.scalars(select(Transaction.external_id).where(
        Transaction.account_id.in_(target_ids), Transaction.external_id.in_(fps)))) if fps else set()
    out, unmapped = [], set()
    for row, pocket, fp in routed:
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
            "duplicate": fp is not None and fp in existing,
            "kind": _kind(row),
            "pocket": pocket,  # где ЛЯЖЕТ строка: имя копилки или null (основной счёт)
        })
    return {"rows": out, "total": len(out),
            "duplicates": sum(r["duplicate"] for r in out), "unmapped": sorted(unmapped)}


@router.post("/commit")
async def commit(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, cat_by_c24, other = await _prepare(account_id, file, s)
    main = _main_kontoname(rows)
    pocket_names = sorted({_kontoname(r) for r in rows} - {main, ""})
    pockets_by_name = {n: await pocket_svc.get_or_create(s, acc.id, n) for n in pocket_names}
    values = []
    for row in rows:
        kn = _kontoname(row)
        target = acc if (kn == main or not kn) else pockets_by_name[kn]
        values.append(_tx_values(target, row, _fp(target.id, row), cat_by_c24, other))
    inserted = 0
    if values:
        stmt = pg_insert(Transaction).values(values).on_conflict_do_nothing(
            constraint="uq_tx_account_external").returning(Transaction.id)
        inserted = len((await s.execute(stmt)).all())
    await s.commit()
    return {"inserted": inserted, "skipped": len(values) - inserted}
