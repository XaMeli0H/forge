from datetime import datetime, timezone

from app import metrics_service
from app.models import Account, Debt, Investment, Metric, Transaction


async def _acc(session) -> Account:
    a = Account(name="C24", currency="EUR", kind="bank")
    session.add(a)
    await session.commit()
    return a


async def _tx(session, acc, amount, day, kind="regular") -> None:
    session.add(Transaction(
        account_id=acc.id, amount_minor=amount, currency="EUR", amount_base_minor=amount,
        occurred_at=datetime.fromisoformat(f"{day}T12:00:00+00:00"),
        merchant="x", source="manual", kind=kind))
    await session.commit()


def _freeze(monkeypatch, iso: str) -> None:
    monkeypatch.setattr(metrics_service, "_today",
                        lambda: datetime.fromisoformat(iso).date())


async def test_expenses_vs_prev_month_is_day_to_day(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    acc = await _acc(session)
    await _tx(session, acc, -10000, "2026-08-05")
    await _tx(session, acc, -50000, "2026-07-03")
    await _tx(session, acc, -90000, "2026-07-25")     # позже 16-го — в счёт не идёт
    session.add(Metric(title="Расходы", unit="€", source="finance_auto",
                       auto_kind="expenses_vs_prev_month", rival_kind="prev_period",
                       rival_label="июль", direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "100.00" and m["rival_value"] == "500.00"
    assert m["is_green"] is True                       # тратим меньше — выигрываем


async def test_savings_rate_without_income_shows_nothing(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    acc = await _acc(session)
    await _tx(session, acc, -10000, "2026-08-05")
    session.add(Metric(title="Норма сбережений", unit="%", source="finance_auto",
                       auto_kind="savings_rate", rival_kind="target",
                       rival_label="таргет 20%", rival_value=20,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] is None and m["is_green"] is False


async def test_savings_rate_counts_income_and_expenses(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    acc = await _acc(session)
    await _tx(session, acc, 200000, "2026-08-01")
    await _tx(session, acc, -150000, "2026-08-05")
    await _tx(session, acc, -99999, "2026-08-06", kind="transfer")   # перевод не расход
    session.add(Metric(title="Норма сбережений", unit="%", source="finance_auto",
                       auto_kind="savings_rate", rival_kind="target", rival_value=20,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "25.00" and m["is_green"] is True


async def test_debt_burndown_reports_nearest_deadline(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    session.add(Debt(direction="lent", counterparty="Рома", amount_minor=15000,
                     currency="EUR", issued_at=datetime(2026, 8, 1).date(),
                     due_date=datetime(2026, 8, 30).date(), status="open"))
    session.add(Metric(title="Долги", unit="€", source="finance_auto",
                       auto_kind="debt_burndown", rival_kind="target",
                       rival_label="ноль", rival_value=0,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "150.00" and m["is_green"] is False
    assert "2026-08-30" in m["hint"]


async def test_invest_vs_benchmark(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    session.add(Investment(kind="stock", name="VWCE", currency="EUR",
                           cost_minor=100000, value_minor=112500))
    session.add(Metric(title="Портфель", unit="%", source="finance_auto",
                       auto_kind="invest_vs_benchmark", rival_kind="benchmark",
                       rival_label="бенчмарк 8%", rival_value=8,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "12.50" and m["is_green"] is True


async def test_manual_metric_is_returned_as_is(client, session) -> None:
    session.add(Metric(title="Вес", unit="кг", source="manual", my_value=82,
                       rival_kind="target", rival_label="таргет 78", rival_value=78,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "82.0000"      # Numeric(18,4) отдаётся строкой как есть
    assert m["is_green"] is False


async def test_patch_manual_metric(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual", my_value=82,
                            rival_kind="target", rival_value=78,
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "77.5"})
    assert r.status_code == 200 and r.json()["is_green"] is True


async def test_metrics_sorted_and_inactive_hidden(client, session) -> None:
    session.add(Metric(title="Вторая", source="manual", sort_order=2, direction="higher_wins"))
    session.add(Metric(title="Первая", source="manual", sort_order=1, direction="higher_wins"))
    session.add(Metric(title="Скрытая", source="manual", sort_order=0,
                       direction="higher_wins", is_active=False))
    await session.commit()

    titles = [m["title"] for m in (await client.get("/metrics")).json()]
    assert titles == ["Первая", "Вторая"]
