import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app import fx, metrics_service
from app.models import Account, Debt, Investment, Metric, Transaction


@pytest.fixture(autouse=True)
def _fx_cache_clean():
    """Фейковые курсы не должны переживать тест и течь в другие файлы
    (см. tests/test_transactions_api.py — тот же приём)."""
    fx._cache.clear()
    yield
    fx._cache.clear()


async def _acc(session, currency: str = "EUR") -> Account:
    a = Account(name=f"acc-{currency}", currency=currency, kind="bank")
    session.add(a)
    await session.commit()
    return a


async def _tx(session, acc, amount, day, kind="regular") -> None:
    session.add(Transaction(
        account_id=acc.id, amount_minor=amount, currency=acc.currency, amount_base_minor=amount,
        occurred_at=datetime.fromisoformat(f"{day}T12:00:00+00:00"),
        merchant="x", source="manual", kind=kind))
    await session.commit()


def _freeze(monkeypatch, iso: str) -> None:
    monkeypatch.setattr(metrics_service, "_today",
                        lambda: datetime.fromisoformat(iso).date())


def _fake_uah_rate(monkeypatch, value: str) -> None:
    async def fake(_d: date) -> Decimal:
        return Decimal(value)
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)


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
    await _tx(session, acc, -99999, "2026-08-06", kind="transfer")      # перевод не расход
    # Компенсация гасит часть траты и НЕ является доходом (spent_expr, а не
    # «наивная» сумма отрицательных сумм) — тест ловит обе ошибки разом:
    # если считать доход по всем положительным суммам, savings_rate вырастет
    # сильнее, чем даёт правильная формула; если игнорировать компенсацию в
    # расходах — результат тоже разъедется.
    await _tx(session, acc, 20000, "2026-08-07", kind="compensation")
    session.add(Metric(title="Норма сбережений", unit="%", source="finance_auto",
                       auto_kind="savings_rate", rival_kind="target", rival_value=20,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    # доход 200000, расход (spent_expr) = 150000 - 20000 = 130000
    # (200000 - 130000) / 200000 * 100 = 35.00%
    assert m["my_value"] == "35.00" and m["is_green"] is True


async def test_debt_burndown_reports_nearest_deadline(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    # Метрика — это то, что должен Я (borrowed), а не то, что должны мне
    # (lent, актив) — см. test_debt_burndown_ignores_lent_debts ниже.
    session.add(Debt(direction="borrowed", counterparty="Рома", amount_minor=15000,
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


async def test_debt_burndown_ignores_lent_debts(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    # То, что должны МНЕ, — актив, а не долговая нагрузка; /summary их честно
    # разделяет, метрика должна вести себя так же и не показывать «Долги» там,
    # где на самом деле «мне должны».
    session.add(Debt(direction="lent", counterparty="Рома", amount_minor=15000,
                     currency="EUR", issued_at=datetime(2026, 8, 1).date(),
                     due_date=datetime(2026, 8, 30).date(), status="open"))
    session.add(Metric(title="Долги", unit="€", source="finance_auto",
                       auto_kind="debt_burndown", rival_kind="target",
                       rival_label="ноль", rival_value=0,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["my_value"] == "0.00" and m["is_green"] is True
    assert m["hint"] == ""


async def test_debt_burndown_converts_currencies(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    _fake_uah_rate(monkeypatch, "45.00")
    session.add(Debt(direction="borrowed", counterparty="Рома", amount_minor=15000,
                     currency="EUR", issued_at=datetime(2026, 8, 1).date(),
                     due_date=datetime(2026, 8, 30).date(), status="open"))
    session.add(Debt(direction="borrowed", counterparty="Аня", amount_minor=450000,
                     currency="UAH", issued_at=datetime(2026, 8, 1).date(),
                     due_date=datetime(2026, 9, 1).date(), status="open"))
    session.add(Metric(title="Долги", unit="€", source="finance_auto",
                       auto_kind="debt_burndown", rival_kind="target",
                       rival_label="ноль", rival_value=0,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    # 150.00 EUR + (4500.00 UAH / 45.00) = 150.00 + 100.00 = 250.00 EUR
    assert m["my_value"] == "250.00"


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


async def test_invest_vs_benchmark_converts_currencies(client, session, monkeypatch) -> None:
    _freeze(monkeypatch, "2026-08-16")
    _fake_uah_rate(monkeypatch, "45.00")
    # EUR-позиция и UAH-позиция нельзя складывать в минорах напрямую — иначе
    # результат расходится с /summary на порядок (см. ревью §4).
    session.add(Investment(kind="stock", name="VWCE", currency="EUR",
                           cost_minor=100000, value_minor=112500))
    session.add(Investment(kind="stock", name="UA-shares", currency="UAH",
                           cost_minor=4500000, value_minor=5400000))
    session.add(Metric(title="Портфель", unit="%", source="finance_auto",
                       auto_kind="invest_vs_benchmark", rival_kind="benchmark",
                       rival_label="бенчмарк 8%", rival_value=8,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    # cost = 1000 EUR + 45000/45=1000 EUR = 2000 EUR
    # value = 1125 EUR + 54000/45=1200 EUR = 2325 EUR
    # (2325-2000)/2000*100 = 16.25%
    assert m["my_value"] == "16.25"


async def test_invest_vs_benchmark_shows_nothing_when_fx_unavailable(
    client, session, monkeypatch,
) -> None:
    _freeze(monkeypatch, "2026-08-16")

    async def fail(_d: date) -> Decimal:
        raise fx.FxUnavailable("НБУ лёг")
    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fail)
    session.add(Investment(kind="stock", name="UA-shares", currency="UAH",
                           cost_minor=4500000, value_minor=5400000))
    session.add(Metric(title="Портфель", unit="%", source="finance_auto",
                       auto_kind="invest_vs_benchmark", rival_kind="benchmark",
                       rival_value=8, direction="higher_wins", sort_order=1))
    await session.commit()

    # Пульт — главный ежедневный экран, он не имеет права падать оттого,
    # что лёг НБУ: прочерк вместо 503.
    r = await client.get("/metrics")
    assert r.status_code == 200
    assert r.json()[0]["my_value"] is None


async def test_manual_metric_is_returned_as_is(client, session) -> None:
    session.add(Metric(title="Вес", unit="кг", source="manual", my_value=82,
                       rival_kind="target", rival_label="таргет 78", rival_value=78,
                       direction="lower_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    # Единый формат вывода — 2 знака, а не «как лежит в Numeric(18,4)»:
    # иначе карточка авто-метрики (0.00) и ручной (82.0000) выглядят разно.
    assert m["my_value"] == "82.00"
    assert m["is_green"] is False


async def test_manual_metric_with_prev_period_rival_keeps_configured_value(
    client, session,
) -> None:
    # rival_kind="prev_period" вычисляется только у авто-метрик; у ручной
    # вычисленного соперника нет, и настроенный rival_value не должен
    # молча теряться (ревью §6).
    session.add(Metric(title="Ручная", unit="", source="manual", my_value=10,
                       rival_kind="prev_period", rival_value=5,
                       direction="higher_wins", sort_order=1))
    await session.commit()

    m = (await client.get("/metrics")).json()[0]
    assert m["rival_value"] == "5.00"


async def test_patch_rival_value_allowed_for_manual_prev_period(client, session) -> None:
    # У ручной метрики с rival_kind="prev_period" вычисленного соперника нет
    # (§6 ревью) — запрет из test_patch_rival_value_rejected_for_prev_period
    # касается только finance_auto, где PATCH ни на что не повлиял бы молча.
    session.add(m := Metric(title="Ручная", unit="", source="manual", my_value=10,
                            rival_kind="prev_period", rival_value=5,
                            direction="higher_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"rival_value": "7"})
    assert r.status_code == 200 and r.json()["rival_value"] == "7.00"


async def test_patch_manual_metric(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual", my_value=82,
                            rival_kind="target", rival_value=78,
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "77.5"})
    assert r.status_code == 200 and r.json()["is_green"] is True


async def test_patch_scientific_notation_normalized(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual", my_value=82,
                            rival_kind="target", rival_value=78,
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "1e2"})
    assert r.status_code == 200 and r.json()["my_value"] == "100.00"


async def test_patch_auto_metric_my_value_rejected(client, session) -> None:
    session.add(m := Metric(title="Расходы", unit="€", source="finance_auto",
                            auto_kind="expenses_vs_prev_month", rival_kind="prev_period",
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "10"})
    assert r.status_code == 400


async def test_patch_rival_value_rejected_for_prev_period(client, session) -> None:
    session.add(m := Metric(title="Расходы", unit="€", source="finance_auto",
                            auto_kind="expenses_vs_prev_month", rival_kind="prev_period",
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"rival_value": "10"})
    assert r.status_code == 400


async def test_patch_missing_metric_404(client, session) -> None:
    r = await client.patch(f"/metrics/{uuid.uuid4()}", json={"title": "x"})
    assert r.status_code == 404


async def test_patch_not_a_number_422(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual",
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "много"})
    assert r.status_code == 422


async def test_patch_nan_rejected_and_board_survives(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual",
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "nan"})
    assert r.status_code == 422
    # NaN — валидный Decimal и валидный Postgres numeric: если бы он уехал
    # в БД, is_green сравнивал бы его на каждом GET и ронял всю ручку.
    assert (await client.get("/metrics")).status_code == 200


async def test_patch_infinity_rejected(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual",
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "infinity"})
    assert r.status_code == 422


async def test_patch_overflow_rejected_and_board_survives(client, session) -> None:
    session.add(m := Metric(title="Вес", unit="кг", source="manual",
                            direction="lower_wins", sort_order=1))
    await session.commit()

    r = await client.patch(f"/metrics/{m.id}", json={"my_value": "999999999999999999999"})
    assert r.status_code == 422
    # Не должно ломать транзакцию/сессию для последующих запросов.
    assert (await client.get("/metrics")).status_code == 200


async def test_metrics_sorted_and_inactive_hidden(client, session) -> None:
    session.add(Metric(title="Вторая", source="manual", sort_order=2, direction="higher_wins"))
    session.add(Metric(title="Первая", source="manual", sort_order=1, direction="higher_wins"))
    session.add(Metric(title="Скрытая", source="manual", sort_order=0,
                       direction="higher_wins", is_active=False))
    await session.commit()

    titles = [m["title"] for m in (await client.get("/metrics")).json()]
    assert titles == ["Первая", "Вторая"]
