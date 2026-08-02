from pathlib import Path

from sqlalchemy import select

from app.models import Account, Category, Transaction
from app.pockets import UNATTRIBUTED

FIX = (Path(__file__).parent / "fixtures" / "c24_sample.csv").read_bytes()


async def _setup(session) -> str:
    a = Account(name="C24", currency="EUR")
    session.add_all([a, Category(name="Прочее", icon="▫️", c24_names=[])])
    await session.commit()
    return str(a.id)


async def test_mirrors_created_and_linked(client, session) -> None:
    acc = await _setup(session)
    r = (await client.post(f"/imports/c24/commit?account_id={acc}", files={"file": ("t.csv", FIX, "text/csv")})).json()
    assert r["inserted"] == 7                                  # зеркала не в счётчике
    txs = (await session.scalars(select(Transaction))).all()
    assert len(txs) == 9                                       # 7 основных + 2 зеркала
    sparen = await session.scalar(select(Account).where(Account.name == "Sparen"))
    unattr = await session.scalar(select(Account).where(Account.name == UNATTRIBUTED))
    assert sparen and sparen.kind == "pocket" and unattr is not None
    out = next(t for t in txs if t.amount_minor == -10000 and t.kind == "transfer")
    mirror = next(t for t in txs if t.id == out.matched_transaction_id)
    assert mirror.account_id == sparen.id and mirror.amount_minor == 10000
    assert mirror.matched_transaction_id == out.id and mirror.external_id.endswith(":mirror")
    back = next(t for t in txs if t.amount_minor == 5000)      # возврат 50 €
    back_mirror = next(t for t in txs if t.id == back.matched_transaction_id)
    assert back_mirror.account_id == unattr.id and back_mirror.amount_minor == -5000


async def test_reimport_idempotent_with_mirrors(client, session) -> None:
    acc = await _setup(session)
    f = {"file": ("t.csv", FIX, "text/csv")}
    await client.post(f"/imports/c24/commit?account_id={acc}", files=f)
    r2 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=f)).json()
    assert r2 == {"inserted": 0, "skipped": 7}
    assert len((await session.scalars(select(Transaction))).all()) == 9


async def test_preview_marks_transfers(client, session) -> None:
    acc = await _setup(session)
    body = (await client.post(f"/imports/c24/preview?account_id={acc}", files={"file": ("t.csv", FIX, "text/csv")})).json()
    tr = [row for row in body["rows"] if row.get("kind") == "transfer"]
    assert len(tr) == 2 and tr[0]["pocket"] == "Sparen" and tr[1]["pocket"] is None
