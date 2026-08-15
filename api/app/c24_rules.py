"""Чистые правила импорта C24: классификация типа операции и разрешение категории.
Без БД/сети — юнит-тесты. Используется routers/imports.py."""
from __future__ import annotations

import re

TRANSFER_TYPES: set[str] = {"Pocket-Umbuchung", "Sparen"}
ATM_TYPE = "Bargeldabhebung"

_WS = re.compile(r"\s+")


def is_transfer(transaktionstyp: str) -> bool:
    """Внутреннее перемещение (в «потрачено»/объём не идёт): копилки, Sparen, снятие налички."""
    return transaktionstyp in TRANSFER_TYPES or transaktionstyp == ATM_TYPE


def is_atm(transaktionstyp: str) -> bool:
    return transaktionstyp == ATM_TYPE


def norm_merchant(s: str) -> str:
    return _WS.sub(" ", (s or "").strip().lower())


def resolve_category(c24_category, merchant, cat_by_c24, merchant_rules):
    """Гибрид: C24-категория → правило по получателю → «нужно уточнить».
    Возвращает (category | None, needs_category: bool)."""
    if c24_category and c24_category.lower() in cat_by_c24:
        return cat_by_c24[c24_category.lower()], False
    m = norm_merchant(merchant)
    if m and m in merchant_rules:
        return merchant_rules[m], False
    return None, True
