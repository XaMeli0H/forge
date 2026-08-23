"""Стартовые данные. Счета идемпотентно по имени; у категорий c24_names и kind
перезаписываются (upsert маппинга), имя/иконка существующих не трогаются."""
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.models import Account, Category, Metric

ACCOUNTS = [("C24", "EUR", "bank"), ("Монобанк", "UAH", "bank"), ("Наличные", "EUR", "cash")]
# c24_names — ТОЧНЫЕ строки колонки Kategorie реального экспорта C24
# (включая пробел после слэша в "Restaurant/ Café/ Bar" и "Bankkarten/ -konten").
# kind: expense — расходная, income — доходная, transfer — служебная для
# переводов. Форма операции показывает список под выбранный тумблер.
CATEGORIES: list[tuple[str, str, list[str], str]] = [
    ("Продукты", "🛒", ["Lebensmittel"], "expense"),
    ("Транспорт", "🚕", ["Mobilität"], "expense"),
    ("Жильё", "🏠", ["Wohnen & Haushalt", "Internet & Mobilfunk", "Wohnen", "Miete"], "expense"),
    ("Подписки", "🔁", ["Abonnements", "Streaming"], "expense"),
    ("Кафе и рестораны", "🍽", ["Restaurant/ Café/ Bar", "Gastronomie"], "expense"),
    ("Здоровье", "🩺", ["Gesundheit", "Apotheke"], "expense"),
    ("Развлечения", "🎬", ["Freizeit & Unterhaltung", "Reisen & Urlaub"], "expense"),
    ("Покупки", "🛍", ["Shopping"], "expense"),
    ("Доход", "💼", ["Weitere Einnahmen", "Einkommen"], "income"),
    ("Зарплата", "🏦", ["Gehalt"], "income"),
    ("Подработка", "🛠", [], "income"),
    ("Возврат и кэшбэк", "↩️", [], "income"),
    ("Подарок", "🎁", [], "income"),
    ("Проценты и дивиденды", "📈", [], "income"),
    ("Переводы", "↔️", ["Umbuchung", "Bargeld"], "transfer"),
    ("Прочее", "▫️", ["Weitere Ausgaben", "Bankkarten/ -konten"], "expense"),
    ("Уход за собой", "💈", ["Wellness & Beauty"], "expense"),
    ("Гадость", "🚬", [], "expense"),
]
# Стартовые метрики табло «ты против соперника» (§4.3): расходы день-к-дню
# против прошлого месяца, норма сбережений против таргета, долги против нуля,
# портфель против бенчмарка.
METRICS = [
    ("Расходы месяца", "€", "expenses_vs_prev_month", "prev_period",
     "прошлый месяц", None, "lower_wins", 1),
    ("Норма сбережений", "%", "savings_rate", "target", "таргет 20%", 20, "higher_wins", 2),
    ("Долги", "€", "debt_burndown", "target", "ноль", 0, "lower_wins", 3),
    ("Портфель", "%", "invest_vs_benchmark", "benchmark", "бенчмарк 8%", 8, "higher_wins", 4),
]


async def apply(s: AsyncSession) -> None:
    for name, cur, kind in ACCOUNTS:
        if not await s.scalar(select(Account).where(Account.name == name)):
            s.add(Account(name=name, currency=cur, kind=kind))
    for name, icon, c24, kind in CATEGORIES:
        existing = await s.scalar(select(Category).where(Category.name == name))
        if existing:
            existing.c24_names = c24  # идемпотентный upsert маппинга
            existing.kind = kind
        else:
            s.add(Category(name=name, icon=icon, c24_names=c24, kind=kind))
    for title, unit, auto_kind, rival_kind, rival_label, rival_value, direction, order in METRICS:
        # Ключ идемпотентности — auto_kind, а не title: PATCH /metrics/{id}
        # разрешает переименовать карточку, и повторный деплой с поиском по
        # title плодил бы дубли под новым названием.
        existing = await s.scalar(select(Metric).where(Metric.auto_kind == auto_kind))
        if existing:
            continue
        s.add(Metric(title=title, unit=unit, source="finance_auto", auto_kind=auto_kind,
                     rival_kind=rival_kind, rival_label=rival_label,
                     rival_value=rival_value, direction=direction, sort_order=order))
    await s.commit()


async def run() -> None:
    async with SessionLocal() as s:
        await apply(s)


if __name__ == "__main__":
    asyncio.run(run())
