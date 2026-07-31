"""Стартовые данные. Идемпотентно: существующие (по имени) не трогает."""
import asyncio

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Account, Category

ACCOUNTS = [("C24", "EUR", "bank"), ("Монобанк", "UAH", "bank"), ("Наличные", "EUR", "cash")]
CATEGORIES: list[tuple[str, str, list[str]]] = [
    ("Продукты", "🛒", ["Lebensmittel", "Supermarkt", "Drogerie"]),
    ("Транспорт", "🚕", ["Transport", "Mobilität", "Auto", "Tanken"]),
    ("Жильё", "🏠", ["Wohnen", "Miete", "Nebenkosten", "Strom"]),
    ("Подписки", "🔁", ["Abonnements", "Abo", "Streaming"]),
    ("Кафе и рестораны", "🍽", ["Gastronomie", "Restaurant", "Café"]),
    ("Здоровье", "🩺", ["Gesundheit", "Apotheke", "Arzt"]),
    ("Развлечения", "🎬", ["Freizeit", "Unterhaltung", "Entertainment"]),
    ("Покупки", "🛍", ["Shopping", "Einkaufen", "Kleidung", "Elektronik"]),
    ("Доход", "💼", ["Gehalt", "Einkommen", "Gutschrift"]),
    ("Переводы", "↔️", ["Überweisung", "Umbuchung", "Transfer"]),
    ("Прочее", "▫️", []),
]


async def run() -> None:
    async with SessionLocal() as s:
        for name, cur, kind in ACCOUNTS:
            if not await s.scalar(select(Account).where(Account.name == name)):
                s.add(Account(name=name, currency=cur, kind=kind))
        for name, icon, c24 in CATEGORIES:
            if not await s.scalar(select(Category).where(Category.name == name)):
                s.add(Category(name=name, icon=icon, c24_names=c24))
        await s.commit()


if __name__ == "__main__":
    asyncio.run(run())
