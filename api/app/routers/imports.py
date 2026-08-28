import json
import uuid
from collections import Counter
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import c24_rules
from app import goals_autoclose
from app import cash as cash_svc
from app import pockets as pocket_svc
from app import tx_roles
from app.c24 import C24ParseError, C24Row, parse_c24_csv
from app.db import get_session
from app.dedupe import fingerprint
from app.manual_match import DATE_TOLERANCE_DAYS, FileRow, ManualCandidate, match_manual
from app.models import Account, Category, Debt, MerchantRule, Transaction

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
    cats_by_id = {c.id: c for c in cats}
    rules = list(await s.scalars(select(MerchantRule)))
    merchant_rules = {r.merchant_norm: cats_by_id[r.category_id]
                      for r in rules if r.category_id in cats_by_id}
    return acc, rows, cat_by_c24, other, merchant_rules


def _resolve(row: C24Row, cat_by_c24, merchant_rules):
    """Перевод физлицу → всегда спрашиваем; иначе merchant → категория C24 → «уточнить».
    Возвращает (category | None, needs_category: bool)."""
    if c24_rules.always_ask(row.raw.get("Transaktionstyp", ""), row.amount_minor):
        return None, True
    return c24_rules.resolve_category(row.c24_category, row.merchant, cat_by_c24, merchant_rules)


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
    t = row.raw.get("Transaktionstyp", "")
    if c24_rules.is_atm(t, row.c24_category or ""):
        return "transfer"
    return "transfer" if c24_rules.is_transfer(t) else "regular"


def _fp(target_id: uuid.UUID, row: C24Row) -> str:
    """Отпечаток считается с id ЦЕЛЕВОГО счёта строки (копилочные — с id копилки)."""
    return fingerprint(
        str(target_id), row.booked.isoformat(), row.amount_minor, row.merchant, row.purpose,
        occurred=row.occurred.isoformat() if row.occurred else "",
    )


def _occurred_at(row: C24Row) -> datetime:
    """Реальный C24-экспорт несёт время покупки по карте (Karteneinsatz) — используем
    его, когда есть. Иначе (переводы, зачисления, комиссии) — дата проводки в полдень UTC."""
    if row.occurred is not None:
        return row.occurred.replace(tzinfo=timezone.utc)
    return datetime.combine(row.booked, time(12, 0), timezone.utc)


def _booked_at(row: C24Row) -> datetime:
    return datetime.combine(row.booked, time(12, 0), timezone.utc)


def _tx_values(target: Account, row: C24Row, fp: str, category) -> dict:
    return {
        "account_id": target.id, "amount_minor": row.amount_minor, "currency": target.currency,
        "amount_base_minor": row.amount_minor,  # C24 = EUR = база
        "occurred_at": _occurred_at(row),
        "booked_at": _booked_at(row),
        "merchant": row.merchant, "note": row.purpose,
        "category_id": category.id if category else None,
        "source": "csv_c24", "external_id": fp, "raw_payload": row.raw,
        "status": "confirmed", "kind": _kind(row),
    }


@router.post("/preview")
async def preview(account_id: uuid.UUID, file: UploadFile, s: AsyncSession = Depends(get_session)):
    acc, rows, cat_by_c24, other, merchant_rules = await _prepare(account_id, file, s)
    main = _main_kontoname(rows)
    pocket_names = {_kontoname(r) for r in rows} - {main, ""}
    pockets_by_name: dict[str, Account] = {}
    if pocket_names:
        found = await s.scalars(select(Account).where(
            Account.kind == "pocket", Account.parent_account_id == acc.id,
            Account.name.in_(pocket_names)))
        pockets_by_name = {p.name: p for p in found}
    routed: list[tuple[C24Row, str | None, str | None, uuid.UUID | None]] = []
    for row in rows:
        kn = _kontoname(row)
        if kn == main or not kn:
            routed.append((row, None, _fp(acc.id, row), acc.id))
        else:
            p = pockets_by_name.get(kn)
            routed.append((row, kn, _fp(p.id, row) if p else None, p.id if p else None))
    fps = [fp for _, _, fp, _ in routed if fp]
    target_ids = [acc.id] + [p.id for p in pockets_by_name.values()]
    existing = set(await s.scalars(select(Transaction.external_id).where(
        Transaction.account_id.in_(target_ids), Transaction.external_id.in_(fps)))) if fps else set()
    manual_matches = await _match_manual(s, rows, routed, target_ids)
    out, unmapped = [], set()
    for i, (row, pocket, fp, _target_id) in enumerate(routed):
        cat, needs = _resolve(row, cat_by_c24, merchant_rules)
        ask = c24_rules.always_ask(row.raw.get("Transaktionstyp", ""), row.amount_minor)
        if needs and not ask and row.c24_category:
            unmapped.add(row.c24_category)
        mm = manual_matches.get(str(i))
        out.append({
            "booked": row.booked.isoformat(), "amount_minor": row.amount_minor,
            "merchant": row.merchant, "purpose": row.purpose,
            "c24_category": row.c24_category,
            "category_id": str(cat.id) if cat else None,
            "category_name": cat.name if cat else None,
            "needs_category": needs,
            "ask_always": ask,
            "external_id": fp,
            "duplicate": fp is not None and fp in existing,
            "kind": _kind(row),
            "pocket": pocket,
            "manual_match": {
                "id": mm.id, "occurred_at": mm.occurred_at.isoformat(),
                "amount_minor": mm.amount_minor, "merchant": mm.merchant,
            } if mm else None,
        })
    return {"rows": out, "total": len(out),
            "duplicates": sum(r["duplicate"] for r in out),
            "needs_category": sum(r["needs_category"] for r in out),
            "unmapped": sorted(unmapped)}


async def _match_manual(
    s: AsyncSession,
    rows: list[C24Row],
    routed: list[tuple[C24Row, str | None, str | None, uuid.UUID | None]],
    target_ids: list[uuid.UUID],
) -> dict[str, ManualCandidate]:
    """Ручные операции (source != csv_c24) целевых счетов файла в окне дат ±1
    день — одним запросом, а не по строке за раз (в реальной выписке их сотни)."""
    if not rows or not target_ids:
        return {}
    booked_dates = [row.booked for row in rows]
    window = timedelta(days=DATE_TOLERANCE_DAYS)
    start = datetime.combine(min(booked_dates) - window, time.min, timezone.utc)
    end = datetime.combine(max(booked_dates) + window, time.max, timezone.utc)
    manual_txs = list(await s.scalars(select(Transaction).where(
        Transaction.account_id.in_(target_ids),
        Transaction.source != "csv_c24",
        Transaction.occurred_at >= start, Transaction.occurred_at <= end)))
    if not manual_txs:
        return {}
    candidates = [
        ManualCandidate(id=str(t.id), account_id=str(t.account_id),
                         occurred_at=t.occurred_at, amount_minor=t.amount_minor, merchant=t.merchant)
        for t in manual_txs
    ]
    file_rows = [
        FileRow(key=str(i), account_id=str(target_id), booked=row.booked, amount_minor=row.amount_minor)
        for i, (row, _pocket, _fp, target_id) in enumerate(routed)
        if target_id is not None
    ]
    return match_manual(file_rows, candidates)


async def _apply_overrides(
    overrides_json: str, merchant_rules: dict, s: AsyncSession
) -> tuple[dict, set[str], dict]:
    """Применяет пользовательские категории. Возвращает
    ({external_id: category_id}, {external_id пропущенных}, {external_id: роль}).
    Роль — словарь {"role": ..., "anchor_external_id": ...}, применяется после
    вставки: до неё у операций ещё нет id."""
    by_extid: dict[str, uuid.UUID] = {}
    skipped: set[str] = set()
    roles: dict[str, dict] = {}
    for ov in json.loads(overrides_json or "[]"):
        extid = ov.get("external_id")
        # skip/роль требуют external_id — без него нечего разносить по строкам;
        # но «выучить» правило по получателю (learn) работает и без него (см. ниже).
        if extid and ov.get("skip"):
            skipped.add(extid)
            continue
        if extid and ov.get("role") in tx_roles.ROLES:
            roles[extid] = {"role": ov["role"],
                            "anchor_external_id": ov.get("anchor_external_id"),
                            "debt_id": ov.get("debt_id")}
        try:
            cat_id = uuid.UUID(ov["category_id"])
        except (KeyError, ValueError, TypeError):
            continue
        if extid:
            by_extid[extid] = cat_id
        if ov.get("learn") and ov.get("merchant"):
            cat = await s.get(Category, cat_id)
            if not cat:
                continue
            mn = c24_rules.norm_merchant(ov["merchant"])
            existing = (await s.scalars(
                select(MerchantRule).where(MerchantRule.merchant_norm == mn))).first()
            if existing:
                existing.category_id = cat_id
            else:
                s.add(MerchantRule(merchant_norm=mn, category_id=cat_id))
            merchant_rules[mn] = cat
    await s.flush()
    return by_extid, skipped, roles


@router.post("/commit")
async def commit(account_id: uuid.UUID, file: UploadFile,
                 overrides: str = Form("[]"), s: AsyncSession = Depends(get_session)):
    acc, rows, cat_by_c24, other, merchant_rules = await _prepare(account_id, file, s)
    override_by_extid, skipped_extids, role_by_extid = await _apply_overrides(
        overrides, merchant_rules, s)

    main = _main_kontoname(rows)
    pocket_names = sorted({_kontoname(r) for r in rows} - {main, ""})
    pockets_by_name = {n: await pocket_svc.get_or_create(s, acc.id, n) for n in pocket_names}
    values = []
    # отпечаток → строка ЭТОЙ заливки: роли применяем только среди них, и сама
    # строка нужна, чтобы отличить обычную трату от перевода/снятия наличных
    row_by_fp: dict[str, C24Row] = {}
    for row in rows:
        kn = _kontoname(row)
        target = acc if (kn == main or not kn) else pockets_by_name[kn]
        fp = _fp(target.id, row)
        if fp in skipped_extids:
            continue
        if fp in override_by_extid:
            cat = await s.get(Category, override_by_extid[fp]) or other
        else:
            cat, _ = _resolve(row, cat_by_c24, merchant_rules)
            cat = cat or other
        values.append(_tx_values(target, row, fp, cat))
        row_by_fp[fp] = row

    # Снятие в банкомате → парная запись на счёте «Наличные» (иначе деньги «исчезнут»).
    cash_values = []
    atm_rows = [r for r in rows
                if c24_rules.is_atm(r.raw.get("Transaktionstyp", ""), r.c24_category or "")
                and _fp(acc.id, r) not in skipped_extids]
    if atm_rows:
        cash = await cash_svc.get_or_create(s)
        for row in atm_rows:
            cash_values.append({
                "account_id": cash.id, "amount_minor": -row.amount_minor,  # −(−50)=+50
                "currency": "EUR", "amount_base_minor": -row.amount_minor,
                "occurred_at": _occurred_at(row), "booked_at": _booked_at(row),
                "merchant": "Снятие C24", "note": row.merchant,
                "category_id": None, "source": "csv_c24",
                "external_id": _fp(acc.id, row) + ":cash", "raw_payload": row.raw,
                "status": "confirmed", "kind": "transfer",
            })

    all_values = values + cash_values
    inserted = 0
    if all_values:
        stmt = pg_insert(Transaction).values(all_values).on_conflict_do_nothing(
            constraint="uq_tx_account_external").returning(Transaction.id)
        inserted = len((await s.execute(stmt)).all())

    # Связываем ноги снятия взаимными ссылками: без них роль «наличные» потом
    # нечем снять — парную запись не найти.
    for row in atm_rows:
        src_fp = _fp(acc.id, row)
        src = (await s.scalars(select(Transaction).where(
            Transaction.external_id == src_fp))).first()
        pair = (await s.scalars(select(Transaction).where(
            Transaction.external_id == src_fp + ":cash"))).first()
        if src and pair:
            src.matched_transaction_id = pair.id
            pair.matched_transaction_id = src.id

    # Роли — вторым проходом: до вставки у операций нет id, цеплять компенсацию не к чему.
    for extid, spec in role_by_extid.items():
        # external_id nullable — у ручных/долговых/копилочных операций он NULL,
        # и Transaction.external_id == extid для чужого/битого extid ничего не
        # найдёт, а вот extid не из ЭТОЙ заливки может случайно совпасть с чужой
        # строкой другого импорта. Сверяемся с отпечатками именно этого прогона.
        if extid not in row_by_fp:
            continue
        # Роль ставится только на обычную трату: у копилочного перевода
        # (Pocket-Umbuchung/Sparen) и у взноса наличных уже своя механика — роль
        # поверх неё сломала бы и «потрачено», и связь с парной ногой.
        if _kind(row_by_fp[extid]) != "regular":
            continue
        tx = (await s.scalars(select(Transaction).where(
            Transaction.external_id == extid))).first()
        if not tx:
            continue
        if spec["role"] == "compensation":
            anchor_ext = spec.get("anchor_external_id")
            if not anchor_ext or anchor_ext not in row_by_fp:
                continue
            anchor = (await s.scalars(select(Transaction).where(
                Transaction.external_id == anchor_ext))).first()
            if not anchor:
                continue
            if tx_roles.check_compensation(
                    same_tx=anchor.id == tx.id, anchor_kind=anchor.kind,
                    anchor_amount_minor=anchor.amount_minor, amount_minor=tx.amount_minor,
                    anchor_currency=anchor.currency, currency=tx.currency):
                # Некорректную разметку молча пропускаем: одна кривая строка не
                # должна валить импорт остальных трёхсот.
                continue
            tx.kind, tx.offsets_transaction_id = "compensation", anchor.id
            tx.category_id = anchor.category_id
        elif spec["role"] == "debt_issue" and spec.get("debt_id"):
            try:
                debt_uuid = uuid.UUID(spec["debt_id"])
            except (ValueError, TypeError, AttributeError):
                continue
            debt = await s.get(Debt, debt_uuid)
            if not debt or tx_roles.check_debt_issue(
                    direction=debt.direction, amount_minor=tx.amount_minor,
                    currency=tx.currency, debt_currency=debt.currency):
                continue
            tx.kind, tx.debt_id, tx.is_debt_issue = "debt", debt.id, True

    await goals_autoclose.close_funded(s)
    await s.commit()
    return {"inserted": inserted, "skipped": len(all_values) - inserted}
