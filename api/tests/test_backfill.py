"""Бэкфилл-миграция 0003: существующие строки на C24 → маршрутизация по Kontoname.

Реальный экспорт C24 мультисчётный, но старые строки (импортированы до Task 3) все
легли на основной счёт. Миграция чинит прошлое без переимпорта:
  • main-сторона Pocket-Umbuchung (Kontoname == мажоритарный) → kind='transfer',
    счёт и external_id НЕ меняются;
  • копилочные стороны (Kontoname ≠ мажоритарный) → перенос на счёт-копилку
    (создать по имени Kontoname, kind=pocket, parent = текущий счёт строки) +
    пересчёт external_id с id копилки (иначе повторный импорт задвоит) +
    kind='transfer' ТОЛЬКО для Pocket-Umbuchung (Zinszahlung остаётся regular).
Синтетических зеркал нет (отменены контроллером). matched_transaction_id не ставим.
Идемпотентно: transfer-строки и строки на счёте-копилке пропускаются.

Алгоритм fingerprint продублирован внутри миграции (данные-миграции заморожены —
импорт из app/ запрещён); тесты ниже кросс-сверяют его с app.dedupe.fingerprint.
"""
import importlib.util
import pathlib
from datetime import datetime, timezone

from sqlalchemy import select

from app.dedupe import fingerprint
from app.models import Account, Transaction

_MIG = pathlib.Path(__file__).parents[1] / "alembic/versions/0003_backfill_pocket_transfers.py"
_spec = importlib.util.spec_from_file_location("mig0003", _MIG)
mig = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mig)


def _purpose(raw: dict) -> str:
    for key in ("Verwendungszweck", "Beschreibung"):
        if (raw.get(key) or "").strip():
            return raw[key].strip()
    return ""


async def _mk(session, acc, amount: int, raw: dict, external_id: str) -> Transaction:
    booked = datetime.strptime(raw["Buchungsdatum"], "%d.%m.%Y").replace(tzinfo=timezone.utc)
    t = Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=booked, booked_at=booked,
        merchant=raw.get("Zahlungsempfänger", ""), note=_purpose(raw),
        source="csv_c24", external_id=external_id, kind="regular", raw_payload=raw,
    )
    session.add(t)
    return t


# --- fingerprint cross-checks: алгоритм миграции байт-в-байт равен app.dedupe -------

def test_migration_fingerprint_byte_identical_to_app() -> None:
    acc = "9b1c0e3a-0000-4000-8000-000000000001"
    # тот же порядок частей / тот же sha256
    assert mig._fingerprint(acc, "2026-07-29", -3490, "REWE Markt", "Einkauf Danke") == \
        fingerprint(acc, "2026-07-29", -3490, "REWE Markt", "Einkauf Danke")
    # нормализация (strip + lower + схлопывание пробелов) совпадает
    assert mig._fingerprint(acc, "2026-07-29", -3490, "  rewe   markt ", "einkauf danke") == \
        fingerprint(acc, "2026-07-29", -3490, "REWE Markt", "Einkauf Danke")
    # непустой occurred включается в хеш идентично; пустой — нет
    assert mig._fingerprint(acc, "2026-07-27", -540, "W", "", "2026-07-27T06:10:00") == \
        fingerprint(acc, "2026-07-27", -540, "W", "", occurred="2026-07-27T06:10:00")
    assert mig._fingerprint(acc, "2026-07-27", -540, "W", "") == \
        fingerprint(acc, "2026-07-27", -540, "W", "", occurred="")


def test_migration_row_fp_reconstructs_import_fp() -> None:
    """_fp_for читает raw как imports._fp: booked DD.MM.YYYY→ISO; occurred из
    Karteneinsatz (%d.%m.%Y %H:%M→isoformat); merchant=Zahlungsempfänger;
    purpose = первый непустой из Verwendungszweck, Beschreibung."""
    acc = "9b1c0e3a-0000-4000-8000-000000000002"
    # occurred присутствует, purpose из Verwendungszweck
    assert mig._fp_for(acc, "27.07.2026", "27.07.2026 20:53", "ANTHROPIC", "Sub", "ignored", -1047) == \
        fingerprint(acc, "2026-07-27", -1047, "ANTHROPIC", "Sub", occurred="2026-07-27T20:53:00")
    # occurred пуст, purpose откатывается на Beschreibung
    assert mig._fp_for(acc, "25.07.2026", "", "ACME GmbH", "", "Monatsgehalt Juli", 320000) == \
        fingerprint(acc, "2026-07-25", 320000, "ACME GmbH", "Monatsgehalt Juli", occurred="")


# --- основной сценарий бэкфилла ----------------------------------------------------

async def test_backfill_routes_existing_rows_to_pockets(session) -> None:
    acc = Account(name="C24", currency="EUR")
    session.add(acc)
    await session.flush()
    aid = str(acc.id)

    # Все строки сейчас лежат на C24 (состояние до Task 3): external_id посчитан с id C24.
    raw_a = {"Transaktionstyp": "Pocket-Umbuchung", "Buchungsdatum": "25.07.2026",
             "Karteneinsatz": "", "Zahlungsempfänger": "Sparen", "Verwendungszweck": "",
             "Beschreibung": "", "Kontoname": "C24 Smartkonto"}           # main-сторона
    raw_b = {"Transaktionstyp": "Pocket-Umbuchung", "Buchungsdatum": "25.07.2026",
             "Karteneinsatz": "", "Zahlungsempfänger": "C24 Smartkonto", "Verwendungszweck": "",
             "Beschreibung": "", "Kontoname": "Sparen"}                    # копилочная сторона
    raw_c = {"Transaktionstyp": "Zinszahlung", "Buchungsdatum": "26.07.2026",
             "Karteneinsatz": "", "Zahlungsempfänger": "C24 Bank", "Verwendungszweck": "Zinsen",
             "Beschreibung": "", "Kontoname": "Sparen"}                    # доход копилки
    raw_d = {"Transaktionstyp": "Abbuchung", "Buchungsdatum": "31.07.2026",
             "Karteneinsatz": "31.07.2026 13:05", "Zahlungsempfänger": "REWE",
             "Verwendungszweck": "", "Beschreibung": "", "Kontoname": "C24 Smartkonto"}
    raw_e = {"Transaktionstyp": "Kartenzahlung", "Buchungsdatum": "30.07.2026",
             "Karteneinsatz": "30.07.2026 12:34", "Zahlungsempfänger": "Lidl",
             "Verwendungszweck": "Lidl sagt Danke", "Beschreibung": "", "Kontoname": "C24 Smartkonto"}

    ext_a = fingerprint(aid, "2026-07-25", -10000, "Sparen", "")
    ext_b = fingerprint(aid, "2026-07-25", 10000, "C24 Smartkonto", "")
    ext_c = fingerprint(aid, "2026-07-26", 12, "C24 Bank", "Zinsen")
    ext_d = fingerprint(aid, "2026-07-31", -900, "REWE", "", occurred="2026-07-31T13:05:00")
    ext_e = fingerprint(aid, "2026-07-30", -198, "Lidl", "Lidl sagt Danke", occurred="2026-07-30T12:34:00")

    await _mk(session, acc, -10000, raw_a, ext_a)
    await _mk(session, acc, 10000, raw_b, ext_b)
    await _mk(session, acc, 12, raw_c, ext_c)
    await _mk(session, acc, -900, raw_d, ext_d)
    await _mk(session, acc, -198, raw_e, ext_e)
    await session.commit()

    conn = await session.connection()
    await conn.run_sync(lambda sc: mig.backfill(sc))
    await session.commit()
    session.expire_all()  # бэкфилл писал сырым SQL мимо identity-map — сбрасываем кэш

    # копилка Sparen создана: kind=pocket, parent = C24, валюта унаследована
    sparen = await session.scalar(select(Account).where(Account.name == "Sparen"))
    assert sparen is not None and sparen.kind == "pocket"
    assert str(sparen.parent_account_id) == aid and sparen.currency == "EUR"

    # новых строк не появилось — только перенос (было 5, стало 5)
    txs = (await session.scalars(select(Transaction))).all()
    assert len(txs) == 5

    on_sparen = [t for t in txs if t.account_id == sparen.id]
    assert sorted(t.amount_minor for t in on_sparen) == [12, 10000]

    back = next(t for t in on_sparen if t.amount_minor == 10000)   # копилочная сторона PU
    zins = next(t for t in on_sparen if t.amount_minor == 12)      # Zinszahlung
    assert back.kind == "transfer"
    assert zins.kind == "regular"                                  # доход копилки, не перевод

    # external_id перенесённых пересчитан с id КОПИЛКИ — кросс-проверка с app.dedupe
    assert back.external_id == fingerprint(str(sparen.id), "2026-07-25", 10000, "C24 Smartkonto", "")
    assert zins.external_id == fingerprint(str(sparen.id), "2026-07-26", 12, "C24 Bank", "Zinsen")
    assert back.external_id != ext_b and zins.external_id != ext_c  # id сменился ⇒ отпечаток другой

    # main-сторона PU осталась на C24, стала transfer, external_id НЕ тронут
    # (acc после expire_all ленив — сверяемся со строкой aid, снятой до бэкфилла)
    main_pu = next(t for t in txs if t.amount_minor == -10000)
    assert str(main_pu.account_id) == aid and main_pu.kind == "transfer"
    assert main_pu.external_id == ext_a

    # обычные строки основного счёта нетронуты
    rewe = next(t for t in txs if t.amount_minor == -900)
    assert str(rewe.account_id) == aid and rewe.kind == "regular" and rewe.external_id == ext_d
    lidl = next(t for t in txs if t.amount_minor == -198)
    assert str(lidl.account_id) == aid and lidl.kind == "regular" and lidl.external_id == ext_e

    # ровно 2 transfer (обе стороны Pocket-Umbuchung); линковка пар отложена
    assert sum(1 for t in txs if t.kind == "transfer") == 2
    assert all(t.matched_transaction_id is None for t in txs)

    # --- идемпотентность: повторный прогон ничего не меняет -----------------------
    before = {str(t.id): (str(t.account_id), t.external_id, t.kind) for t in txs}
    conn = await session.connection()  # прежний закрылся при commit — берём текущий
    await conn.run_sync(lambda sc: mig.backfill(sc))
    await session.commit()
    session.expire_all()

    txs2 = (await session.scalars(select(Transaction))).all()
    accts = (await session.scalars(select(Account))).all()
    assert len(txs2) == 5 and len(accts) == 2      # копилка не задублирована
    after = {str(t.id): (str(t.account_id), t.external_id, t.kind) for t in txs2}
    assert after == before
