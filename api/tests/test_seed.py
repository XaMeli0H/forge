from sqlalchemy import select

from app.models import Category, Metric
from app.seed import CATEGORIES, METRICS, apply


def _spec(name: str) -> tuple[str, str, list[str]]:
    return next(c for c in CATEGORIES if c[0] == name)


def test_c24_names_use_real_export_strings() -> None:
    # Точные строки Kategorie из реального экспорта C24 — включая пробел после слэша.
    assert _spec("Кафе и рестораны")[2][0] == "Restaurant/ Café/ Bar"
    assert "Bankkarten/ -konten" in _spec("Прочее")[2]
    assert "Weitere Ausgaben" in _spec("Прочее")[2]
    assert _spec("Транспорт")[2] == ["Mobilität"]
    assert "Freizeit & Unterhaltung" in _spec("Развлечения")[2]
    assert "Wohnen & Haushalt" in _spec("Жильё")[2]
    assert "Weitere Einnahmen" in _spec("Доход")[2]
    assert "Umbuchung" in _spec("Переводы")[2]


async def test_seed_upserts_c24_names_but_keeps_name_and_icon(session) -> None:
    # Существующая категория: маппинг перезаписывается (идемпотентный upsert),
    # имя и иконка (в т.ч. изменённая пользователем) не трогаются.
    session.add(Category(name="Продукты", icon="🥕", c24_names=["устаревший"]))
    await session.commit()
    await apply(session)
    cats = {c.name: c for c in await session.scalars(select(Category))}
    assert cats["Продукты"].c24_names == ["Lebensmittel"]
    assert cats["Продукты"].icon == "🥕"
    assert len(cats) == len(CATEGORIES)  # остальные категории досозданы
    # Повторный прогон ничего не меняет
    await apply(session)
    cats2 = {c.name: c for c in await session.scalars(select(Category))}
    assert len(cats2) == len(CATEGORIES)
    assert cats2["Продукты"].c24_names == ["Lebensmittel"]


async def test_new_categories_present(session) -> None:
    from sqlalchemy import select

    from app.models import Category
    from app.seed import apply

    await apply(session)
    by_name = {c.name: c for c in await session.scalars(select(Category))}
    assert "Уход за собой" in by_name
    assert "Wellness & Beauty" in by_name["Уход за собой"].c24_names
    assert "Гадость" in by_name
    # своей категории в C24 нет — назначается вручную, дальше подхватит merchant_rule
    assert by_name["Гадость"].c24_names == []


async def test_seed_metrics_idempotent_and_keyed_by_auto_kind(session) -> None:
    await apply(session)
    metrics = list(await session.scalars(select(Metric)))
    assert len(metrics) == len(METRICS)

    # Переименовали карточку через PATCH — идемпотентность сида держится
    # на auto_kind, а не на title, иначе повторный прогон досоздал бы дубль
    # под новым названием (title не уникален и меняется пользователем).
    renamed = next(m for m in metrics if m.auto_kind == "debt_burndown")
    renamed.title = "Мои долги"
    await session.commit()

    await apply(session)
    metrics2 = list(await session.scalars(select(Metric)))
    assert len(metrics2) == len(METRICS)
    assert any(m.title == "Мои долги" for m in metrics2)
