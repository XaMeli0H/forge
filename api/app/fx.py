"""Курсы валют. База — EUR. rate = единиц валюты за 1 EUR."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import httpx

_cache: dict[tuple[str, date], Decimal] = {}

NBU_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"


class FxUnavailable(Exception):
    pass


async def _fetch_uah_per_eur(d: date) -> Decimal:
    params = {"valcode": "EUR", "date": d.strftime("%Y%m%d"), "json": ""}
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(NBU_URL, params=params)
            r.raise_for_status()
            data = r.json()
        return Decimal(str(data[0]["rate"]))
    except (httpx.HTTPError, KeyError, IndexError) as e:  # noqa: PERF203
        raise FxUnavailable(f"НБУ недоступен: {e}") from e


async def to_eur_minor(amount_minor: int, currency: str, on: date) -> tuple[int, Decimal]:
    if currency == "EUR":
        return amount_minor, Decimal(1)
    if currency != "UAH":
        raise FxUnavailable(f"валюта {currency} не поддерживается в срезе 1")
    key = (currency, on)
    if key not in _cache:
        _cache[key] = await _fetch_uah_per_eur(on)
    rate = _cache[key]
    base = (Decimal(amount_minor) / rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(base), rate
