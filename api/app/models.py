import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(Text, default="bank")
    is_active: Mapped[bool] = mapped_column(default=True)
    parent_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id"), nullable=True
    )
    target_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(Text, default="")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    c24_names: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    # expense | income | transfer — какой список категорий показать в форме
    # операции. transfer служебный: руками его не выбирают, он для переводов.
    kind: Mapped[str] = mapped_column(Text, default="expense", server_default="expense")


class Debt(Base):
    __tablename__ = "debts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    direction: Mapped[str] = mapped_column(Text)          # lent | borrowed
    counterparty: Mapped[str] = mapped_column(Text)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    issued_at: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="open")
    note: Mapped[str] = mapped_column(Text, default="")
    account_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("account_id", "external_id", name="uq_tx_account_external"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    amount_base_minor: Mapped[int] = mapped_column(BigInteger)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=Decimal(1))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merchant: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    source: Mapped[str] = mapped_column(Text)          # csv_c24 | manual
    external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="confirmed")
    matched_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id"), nullable=True
    )
    # Якорь компенсации: операция, трату по которой она гасит. ON DELETE SET NULL —
    # категория уже скопирована с якоря, поэтому потеря ссылки не ломает статистику.
    offsets_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(Text, default="regular", server_default="regular")
    debt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("debts.id"), nullable=True)
    is_debt_issue: Mapped[bool] = mapped_column(default=False, server_default="false")


class Investment(Base):
    __tablename__ = "investments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(Text)                       # stock | cs_cases | other
    name: Mapped[str] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    ticker: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    cost_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    unit_price_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    value_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    price_source: Mapped[str] = mapped_column(Text, default="manual")   # auto | manual
    last_priced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    alert_price_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    note: Mapped[str] = mapped_column(Text, default="")


class InvestmentValueLog(Base):
    __tablename__ = "investment_value_log"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    investment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("investments.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    value_minor: Mapped[int] = mapped_column(BigInteger)
    cost_minor: Mapped[int] = mapped_column(BigInteger)
    value_base_minor: Mapped[int] = mapped_column(BigInteger)
    cost_base_minor: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")


class MerchantRule(Base):
    """Обучаемое правило «получатель → категория» для импорта C24."""
    __tablename__ = "merchant_rule"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    merchant_norm: Mapped[str] = mapped_column(Text, unique=True)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Goal(Base):
    """Финансовая цель. Прогресс либо привязан к копилке (pocket_id — тогда
    накоплено = её баланс), либо ведётся руками в saved_minor."""
    __tablename__ = "goals"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text)
    target_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    pocket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    saved_minor: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    status: Mapped[str] = mapped_column(Text, default="active")   # active | done
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Каскад (§4.5) и фильтр 4 вопросов (§4.4). У существующих финансовых
    # целей каскад пустой — это законное состояние, UI подсветит «нужен каскад».
    sphere: Mapped[str] = mapped_column(Text, default="", server_default="")
    year_vision: Mapped[str] = mapped_column(Text, default="", server_default="")
    quarter_milestone: Mapped[str] = mapped_column(Text, default="", server_default="")
    week_target: Mapped[str] = mapped_column(Text, default="", server_default="")
    metric_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("metrics.id", ondelete="SET NULL"), nullable=True)
    filter_has_score: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_long_horizon: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_matches_values: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_uses_top_talents: Mapped[bool] = mapped_column(default=True, server_default="true")
    filter_override_conscious: Mapped[bool] = mapped_column(default=False, server_default="false")
    last_progress_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    alt_paths: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(default=False, server_default="false")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Note(Base):
    __tablename__ = "notes"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Metric(Base):
    """Метрика на табло. Значение хранится в единицах `unit` (%, €, шт),
    поэтому Numeric, а не минорные целые: проценты деньгами не являются."""
    __tablename__ = "metrics"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(Text, default="manual")      # manual | finance_auto
    auto_kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    my_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    rival_kind: Mapped[str] = mapped_column(Text, default="target")  # target|prev_period|benchmark|custom
    rival_label: Mapped[str] = mapped_column(Text, default="")
    rival_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    direction: Mapped[str] = mapped_column(Text, default="higher_wins")   # higher_wins | lower_wins
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Move(Base):
    """Ход дня. Один активный ход на дату — уникальность на уровне БД."""
    __tablename__ = "moves"
    __table_args__ = (UniqueConstraint("date", name="uq_move_date"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    date: Mapped[date] = mapped_column(Date)
    goal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(default=False, server_default="false")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Obligation(Base):
    __tablename__ = "obligations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(Text)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DailyVisit(Base):
    """Стрик заходов. Дата — в таймзоне пользователя (Europe/Berlin)."""
    __tablename__ = "daily_visits"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
