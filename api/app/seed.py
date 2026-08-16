"""Стартовые данные. Счета идемпотентно по имени; у категорий c24_names
перезаписываются (upsert маппинга), имя/иконка существующих не трогаются."""
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.models import Account, Category

ACCOUNTS = [("C24", "EUR", "bank"), ("Монобанк", "UAH", "bank"), ("Наличные", "EUR", "cash")]
# c24_names — ТОЧНЫЕ строки колонки Kategorie реального экспорта C24
# (включая пробел после слэша в "Restaurant/ Café/ Bar" и "Bankkarten/ -konten").
CATEGORIES: list[tuple[str, str, list[str]]] = [
    ("Продукты", "🛒", ["Lebensmittel"]),
    ("Транспорт", "🚕", ["Mobilität"]),
    ("Жильё", "🏠", ["Wohnen & Haushalt", "Internet & Mobilfunk", "Wohnen", "Miete"]),
    ("Подписки", "🔁", ["Abonnements", "Streaming"]),
    ("Кафе и рестораны", "🍽", ["Restaurant/ Café/ Bar", "Gastronomie"]),
    ("Здоровье", "🩺", ["Gesundheit", "Apotheke"]),
    ("Развлечения", "🎬", ["Freizeit & Unterhaltung", "Reisen & Urlaub"]),
    ("Покупки", "🛍", ["Shopping"]),
    ("Доход", "💼", ["Weitere Einnahmen", "Einkommen", "Gehalt"]),
    ("Переводы", "↔️", ["Umbuchung", "Bargeld"]),
    ("Прочее", "▫️", ["Weitere Ausgaben", "Bankkarten/ -konten"]),
    ("Уход за собой", "💈", ["Wellness & Beauty"]),
    ("Гадость", "🚬", []),
]


async def apply(s: AsyncSession) -> None:
    for name, cur, kind in ACCOUNTS:
        if not await s.scalar(select(Account).where(Account.name == name)):
            s.add(Account(name=name, currency=cur, kind=kind))
    for name, icon, c24 in CATEGORIES:
        existing = await s.scalar(select(Category).where(Category.name == name))
        if existing:
            existing.c24_names = c24  # идемпотентный upsert маппинга
        else:
            s.add(Category(name=name, icon=icon, c24_names=c24))
    await s.commit()


async def run() -> None:
    async with SessionLocal() as s:
        await apply(s)


if __name__ == "__main__":
    asyncio.run(run())
