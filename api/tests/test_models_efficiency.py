from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import DailyVisit, Goal, Metric, Move, Obligation


async def test_metric_roundtrip(session) -> None:
    m = Metric(title="Норма сбережений", unit="%", source="finance_auto",
               auto_kind="savings_rate", my_value=None,
               rival_kind="target", rival_label="таргет 20%", rival_value=20,
               direction="higher_wins", sort_order=1)
    session.add(m)
    await session.commit()
    got = (await session.scalars(select(Metric))).one()
    assert got.direction == "higher_wins" and got.rival_value == 20


async def test_metric_defaults_with_minimal_fields(session) -> None:
    m = Metric(title="Метрика без настроек")
    session.add(m)
    await session.commit()
    got = (await session.scalars(select(Metric))).one()
    assert got.unit == ""
    assert got.rival_kind == "target"
    assert got.direction == "higher_wins"
    assert got.is_active is True
    assert got.sort_order == 0


async def test_goal_cascade_fields_default_empty(session) -> None:
    g = Goal(title="Отпуск", sphere="Финансы", year_vision="жить без кредитов")
    session.add(g)
    await session.commit()
    got = (await session.scalars(select(Goal))).one()
    assert got.target_minor is None          # цель без денег — законна
    assert got.quarter_milestone == "" and got.week_target == ""
    assert got.alt_paths == []
    assert got.filter_override_conscious is False
    assert got.filter_has_score is True
    assert got.filter_long_horizon is True
    assert got.filter_matches_values is True


async def test_move_one_per_day(session) -> None:
    g = Goal(title="Цель", sphere="Тело", year_vision="бег 10 км")
    session.add(g)
    await session.commit()
    session.add(Move(date=date(2026, 8, 16), goal_id=g.id, title="Пробежка"))
    await session.commit()
    got = (await session.scalars(select(Move))).one()
    assert got.done is False and got.done_at is None

    # Второй ход на ту же дату — нарушение уникальности на уровне БД.
    session.add(Move(date=date(2026, 8, 16), goal_id=g.id, title="Ещё один ход"))
    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()


async def test_obligation_and_visit(session) -> None:
    session.add(Obligation(title="Ревью кода Ромы",
                           taken_at=datetime(2026, 8, 16, tzinfo=timezone.utc)))
    session.add(DailyVisit(date=date(2026, 8, 16)))
    await session.commit()
    assert (await session.scalars(select(Obligation))).one().released_at is None
    assert (await session.scalars(select(DailyVisit))).one().date == date(2026, 8, 16)


async def test_daily_visit_one_per_day(session) -> None:
    session.add(DailyVisit(date=date(2026, 8, 16)))
    await session.commit()

    # Повторный заход в ту же дату — дата это первичный ключ, дублей быть не может.
    session.add(DailyVisit(date=date(2026, 8, 16)))
    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()
