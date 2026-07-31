from pathlib import Path

from app.models import Account, Category

FIX = (Path(__file__).parent / "fixtures" / "c24_sample.csv").read_bytes()

# Реальная фикстура (см. controller notes к Task 9) содержит категории C24:
# Lebensmittel (x2, строки Kiosk Hugo Berlin и Lidl), Freizeit & Unterhaltung
# (ANTHROPIC), Gehalt (Gutschrift), Weitere Einnahmen (SEPA-Überweisung).
# Маппим только Lebensmittel -> «Продукты», остальное падает в «Прочее».


async def _setup(session) -> str:
    a = Account(name="C24", currency="EUR")
    session.add_all([
        a,
        Category(name="Продукты", icon="🛒", c24_names=["Lebensmittel"]),
        Category(name="Прочее", icon="▫️", c24_names=[]),
    ])
    await session.commit()
    return str(a.id)


def _file():
    return {"file": ("tx.csv", FIX, "text/csv")}


async def test_preview(client, session) -> None:
    acc = await _setup(session)
    r = await client.post(f"/imports/c24/preview?account_id={acc}", files=_file())
    body = r.json()
    assert body["total"] == 5 and body["duplicates"] == 0
    first = body["rows"][0]
    assert first["category_name"] == "Продукты" and first["duplicate"] is False
    # Категории без маппинга (не Lebensmittel) уходят в «Прочее» и попадают в unmapped
    assert "Freizeit & Unterhaltung" in body["unmapped"]
    assert "Gehalt" in body["unmapped"]
    assert "Weitere Einnahmen" in body["unmapped"]
    assert "Lebensmittel" not in body["unmapped"]


async def test_commit_idempotent(client, session) -> None:
    acc = await _setup(session)
    r1 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=_file())).json()
    assert r1 == {"inserted": 5, "skipped": 0}
    r2 = (await client.post(f"/imports/c24/commit?account_id={acc}", files=_file())).json()
    assert r2 == {"inserted": 0, "skipped": 5}   # повторная загрузка ничего не дублирует
    pr = (await client.post(f"/imports/c24/preview?account_id={acc}", files=_file())).json()
    assert pr["duplicates"] == 5
