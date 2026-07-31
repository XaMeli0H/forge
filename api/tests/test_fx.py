from datetime import date
from decimal import Decimal

import pytest

from app import fx


async def test_eur_passthrough() -> None:
    assert await fx.to_eur_minor(-3490, "EUR", date(2026, 7, 29)) == (-3490, Decimal(1))


async def test_uah_converts_and_caches(monkeypatch) -> None:
    calls = 0

    async def fake(d: date) -> Decimal:
        nonlocal calls
        calls += 1
        return Decimal("45.00")

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", fake)
    fx._cache.clear()
    base, rate = await fx.to_eur_minor(-45000, "UAH", date(2026, 7, 29))
    assert (base, rate) == (-1000, Decimal("45.00"))   # 450 грн / 45 = 10 €
    await fx.to_eur_minor(-900, "UAH", date(2026, 7, 29))
    assert calls == 1                                   # второй раз — из кеша


async def test_unavailable(monkeypatch) -> None:
    async def boom(d: date) -> Decimal:
        raise fx.FxUnavailable("нет сети")

    monkeypatch.setattr(fx, "_fetch_uah_per_eur", boom)
    fx._cache.clear()
    with pytest.raises(fx.FxUnavailable):
        await fx.to_eur_minor(-100, "UAH", date(2026, 7, 29))
