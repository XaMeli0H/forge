"""Чистые правила импорта C24: классификация типа операции и разрешение категории.
Без БД/сети — юнит-тесты. Используется routers/imports.py."""
from __future__ import annotations

import re

TRANSFER_TYPES: set[str] = {"Pocket-Umbuchung", "Sparen"}
ATM_TYPE = "Bargeldabhebung"
CASH_CATEGORY = "Bargeld"
# Переводы физлицам: категория каждый раз разная (ресторан/развлечения/дом) — спрашиваем всегда.
ALWAYS_ASK_TYPES: set[str] = {"SEPA-Überweisung", "Echtzeit-Überweisung"}

_WS = re.compile(r"\s+")


def is_transfer(transaktionstyp: str) -> bool:
    """Внутреннее перемещение (в «потрачено»/объём не идёт): копилки, Sparen, снятие налички."""
    return transaktionstyp in TRANSFER_TYPES or transaktionstyp == ATM_TYPE


def is_atm(transaktionstyp: str, kategorie: str = "") -> bool:
    """Вывод/внос наличных. C24 проводит его не только как Bargeldabhebung:
    снятие в чужом банкомате приходит как Abbuchung, поэтому смотрим ещё и на
    категорию — она у всех наличных операций одна."""
    return transaktionstyp == ATM_TYPE or kategorie.strip() == CASH_CATEGORY


def always_ask(transaktionstyp: str, amount_minor: int) -> bool:
    """Исходящий перевод физлицу → категорию спрашиваем каждый раз, не запоминаем."""
    return transaktionstyp in ALWAYS_ASK_TYPES and amount_minor < 0


def norm_merchant(s: str) -> str:
    return _WS.sub(" ", (s or "").strip().lower())


def resolve_category(c24_category, merchant, cat_by_c24, merchant_rules):
    """Гибрид: правило по получателю → категория C24 → «нужно уточнить».
    Merchant-first: твоя правка по получателю (напр. JET=кофе, а не заправка) ПОБЕЖДАЕТ
    категорию банка. Возвращает (category | None, needs_category: bool)."""
    m = norm_merchant(merchant)
    if m and m in merchant_rules:
        return merchant_rules[m], False
    if c24_category and c24_category.lower() in cat_by_c24:
        return cat_by_c24[c24_category.lower()], False
    return None, True
