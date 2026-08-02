"""Маршрутизация импорта по Kontoname: мультисчётный экспорт C24.

Реальный экспорт содержит строки ВСЕХ счетов вперемешку (Kontoname меняется
построчно), а пары переводов присутствуют обеими сторонами. Основной счёт
файла — мажоритарный Kontoname; его строки ложатся на выбранный счёт,
остальные — на одноимённые копилки. Синтетических зеркал нет.
"""
from pathlib import Path

from sqlalchemy import select

from app.dedupe import fingerprint
from app.models import Account, Category, Transaction

FIX = (Path(__file__).parent / "fixtures" / "c24_sample.csv").read_bytes()


async def _setup(session) -> str:
    a = Account(name="C24", currency="EUR")
    session.add_all([a, Category(name="Прочее", icon="▫️", c24_names=[])])
    await session.commit()
    return str(a.id)


async def test_commit_routes_rows_by_kontoname(client, session) -> None:
    acc = await _setup(session)
    r = (await client.post(f"/imports/c24/commit?account_id={acc}", files={"file": ("t.csv", FIX, "text/csv")})).json()
    assert r == {"inserted": 8, "skipped": 0}                  # все строки файла, без зеркал
    txs = (await session.scalars(select(Transaction))).all()
    assert len(txs) == 8
    sparen = await session.scalar(select(Account).where(Account.name == "Sparen"))
    assert sparen and sparen.kind == "pocket" and str(sparen.parent_account_id) == acc
    on_sparen = [t for t in txs if t.account_id == sparen.id]
    assert sorted(t.amount_minor for t in on_sparen) == [12, 10000]   # Zinszahlung + возврат пары
    transfers = [t for t in txs if t.kind == "transfer"]
    assert len(transfers) == 2                                 # обе стороны Pocket-Umbuchung
    out = next(t for t in transfers if t.amount_minor == -10000)
    back = next(t for t in transfers if t.amount_minor == 10000)
    assert str(out.account_id) == acc and back.account_id == sparen.id
    # Zinszahlung на Sparen — обычный доход копилки, не перевод
    zins = next(t for t in on_sparen if t.amount_minor == 12)
    assert zins.kind == "regular"
    # отпечаток копилочных строк считан с id ЦЕЛЕВОГО счёта (Sparen), не основного
    assert out.external_id != back.external_id
    assert back.external_id == fingerprint(
        str(sparen.id), "2026-07-25", 10000, "C24 Smartkonto", "")
    # линковка пар отложена до леджера — при импорте не проставляется
    assert all(t.matched_transaction_id is None for t in txs)


async def test_reimport_idempotent_across_accounts(client, session) -> None:
    acc = await _setup(session)
    f = {"file": ("t.csv", FIX, "text/csv")}
    await client.post(f"/imports/c24/commit?account_id={acc}", files=f)
    r2 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=f)).json()
    assert r2 == {"inserted": 0, "skipped": 8}
    assert len((await session.scalars(select(Transaction))).all()) == 8


async def test_preview_kind_and_pocket_placement(client, session) -> None:
    acc = await _setup(session)
    body = (await client.post(f"/imports/c24/preview?account_id={acc}", files={"file": ("t.csv", FIX, "text/csv")})).json()
    rows = body["rows"]
    transfers = [r for r in rows if r.get("kind") == "transfer"]
    assert len(transfers) == 2
    out, back = transfers                                      # порядок файла: сначала C24-сторона
    assert out["pocket"] is None                               # main-сторона лежит на основном счёте
    assert back["pocket"] == "Sparen"                          # копилочная сторона — на копилке
    zins = rows[7]
    assert zins.get("kind") != "transfer" and zins["pocket"] == "Sparen"
    assert all(r["pocket"] is None for r in rows[:6])          # обычные строки основного счёта
