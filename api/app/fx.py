"""Курсы валют. База — EUR. rate = единиц валюты за 1 EUR."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import httpx

from app.obs import timed

_cache: dict[tuple[str, date], Decimal] = {}

NBU_URL = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange"


class FxUnavailable(Exception):
    pass


async def _fetch_uah_per(valcode: str, d: date) -> Decimal:
    params = {"valcode": valcode, "date": d.strftime("%Y%m%d"), "json": ""}
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(NBU_URL, params=params)
            r.raise_for_status()
            data = r.json()
        return Decimal(str(data[0]["rate"]))
    except (httpx.HTTPError, KeyError, IndexError) as e:  # noqa: PERF203
        raise FxUnavailable(f"НБУ недоступен: {e}") from e


async def _fetch_uah_per_eur(d: date) -> Decimal:
    return await _fetch_uah_per("EUR", d)


async def _fetch_uah_per_usd(d: date) -> Decimal:
    return await _fetch_uah_per("USD", d)


async def to_eur_minor(amount_minor: int, currency: str, on: date) -> tuple[int, Decimal]:
    if currency == "EUR":
        return amount_minor, Decimal(1)
    if currency == "UAH":
        key = (currency, on)
        cache_hit = key in _cache
        with timed("fx.convert", currency=currency, cache_hit=cache_hit):
            if not cache_hit:
                _cache[key] = await _fetch_uah_per_eur(on)
            rate = _cache[key]
            base = (Decimal(amount_minor) / rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return int(base), rate
    if currency == "USD":
        key = ("USD", on)
        cache_hit = key in _cache
        with timed("fx.convert", currency=currency, cache_hit=cache_hit):
            if not cache_hit:
                uah_eur = _cache.get(("EURx", on)) or await _fetch_uah_per_eur(on)
                _cache[("EURx", on)] = uah_eur
                _cache[key] = uah_eur / await _fetch_uah_per_usd(on)     # USD за EUR
            rate = _cache[key]
            base = (Decimal(amount_minor) / rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return int(base), rate
    raise FxUnavailable(f"валюта {currency} не поддерживается")
