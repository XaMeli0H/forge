import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, Text,
    UniqueConstraint, func,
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

    # Цель — это ещё и проект верхнего уровня для досок (см. Board.goal_id),
    # поэтому у неё появились цвет, ручной порядок в списке и архив.
    color: Mapped[str] = mapped_column(Text, default="", server_default="")
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)

    # Проработка цели по 17 пунктам. Эти четыре поля отмечают свои пункты
    # автоматически — галочку у них не поставить, пока поле пустое.
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # «Visible — видимая»: цель закреплена на Пульте и потому постоянно на виду.
    pinned: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Промежуточный контроль. Формат тот же, что у повторов карточек
    # (app/recurrence.py): второй формат периодичности в одном приложении —
    # это второй набор краевых случаев с 31-м числом в феврале.
    review_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_next_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Карточка, которой эта цель ЯВЛЯЕТСЯ. Не путать с Card.goal_id — тот
    # отвечает на обратный вопрос, какой цели карточка служит. У самой
    # карточки-цели goal_id пустой.
    #
    # Ссылки образуют цикл на уровне схемы, поэтому порядок вставки фиксирован:
    # сначала карточка, потом цель. nullable на время миграции 0015; после неё
    # цель без карточки не существует.
    # use_alter: goals и cards ссылаются друг на друга, и без отдельного
    # ALTER TABLE SQLAlchemy не может выбрать порядок создания таблиц.
    card_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE", use_alter=True,
                   name="fk_goals_card_id"),
        nullable=True, unique=True)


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
    # Ход может быть выбран из карточки доски. SET NULL, а не CASCADE: ход —
    # запись о прожитом дне, и удаление карточки не должно стирать факт, что
    # день был закрыт.
    card_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cards.id", ondelete="SET NULL"), nullable=True)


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


class Board(Base):
    """Доска канбана.

    goal_id = NULL — доска без цели («Входящие», быт, разовое). Не всё в жизни
    висит на цели, а псевдоцель «Входящие» ломала бы §4.4: у цели обязателен
    непустой year_vision, и она засоряла бы список целей и фильтр.
    """
    __tablename__ = "boards"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BoardColumn(Base):
    """Колонка доски.

    Таблица называется board_columns, а не columns: последнее пересекается с
    information_schema.columns и делает сырые SQL-запросы двусмысленными.

    is_done — единственный источник правды про «выполнено»: карточка в такой
    колонке считается сделанной. Отдельная галочка на карточке рядом с
    положением на доске дала бы два состояния, которые неизбежно разъедутся.
    """
    __tablename__ = "board_columns"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    board_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(Text, default="", server_default="")
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    # Мягкий лимит: превышение подсвечивается, но переносить не запрещает —
    # это личное приложение, а не корпоративный процесс.
    wip_limit: Mapped[int | None] = mapped_column(nullable=True)
    is_done: Mapped[bool] = mapped_column(default=False, server_default="false")
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)


class Card(Base):
    """Карточка задачи.

    Подзадача — это та же карточка с parent_card_id и без колонки. Одно
    понятие вместо двух: подзадачу можно «повысить» до карточки, просто задав
    ей колонку. CHECK гарантирует, что карточка ровно в одном из двух
    состояний — иначе «где она находится» перестало бы иметь один ответ.

    Цель не хранится на карточке: она выводится по цепочке
    карточка → колонка → доска → цель. Один путь вместо двух — рассинхрону
    взяться неоткуда.
    """
    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint(
            "(column_id IS NULL) <> (parent_card_id IS NULL)",
            name="ck_card_column_xor_parent"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    column_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("board_columns.id", ondelete="CASCADE"), nullable=True, index=True)
    parent_card_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    priority: Mapped[str] = mapped_column(Text, default="none", server_default="none")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    done: Mapped[bool] = mapped_column(default=False, server_default="false")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    # Короткое правило вместо RRULE: daily | every:3d | weekly:mo,we,fr |
    # monthly:15 | yearly:03-08. Полный RRULE тянет зависимость ради случаев,
    # которых в личном планировщике не бывает.
    repeat_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    repeat_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Какой цели эта карточка СЛУЖИТ. Проставляется, когда карточка рождается
    # из пункта чек-листа цели; правится вручную для остальных. Заменяет
    # прежнюю цепочку карточка → колонка → доска → цель, которой больше нет.
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"), nullable=True, index=True)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Label(Base):
    """Метка. Глобальная, не привязана к цели: приложение однопользовательское,
    а доски без цели иначе остались бы вообще без меток."""
    __tablename__ = "labels"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(Text, default="", server_default="")
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")


class CardLabel(Base):
    __tablename__ = "card_labels"
    card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), primary_key=True)
    label_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True)


class CardComment(Base):
    __tablename__ = "card_comments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CardEvent(Base):
    """Журнал активности карточки. payload свободной формы (JSONB), потому что
    у разных событий разные поля: у moved — имена колонок, у renamed — старое
    и новое название."""
    __tablename__ = "card_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CardAttachment(Base):
    """Вложение. storage_key — относительный путь внутри attachments_dir,
    filename — оригинальное имя от клиента (только для показа и скачивания,
    на диск оно никогда не попадает)."""
    __tablename__ = "card_attachments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(Text, default="", server_default="")
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    storage_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GoalChecklistItem(Base):
    """Один пункт проработки цели.

    Строки заводятся лениво, при первом заполнении: у новой цели их нет вовсе,
    и это не «ничего не проработано» — авто-пункты считаются по полям цели.

    Составной первичный ключ, а не суррогатный id: у цели ровно одна строка на
    пункт, и это стоит закрепить схемой, а не надеяться, что код не заведёт
    вторую и не перекроет ей первую в выдаче.

    Заголовков и текстов здесь нет — они живут константой во фронте
    (web/src/lib/goalChecklist.ts). Это методология, она меняется вместе с
    кодом; в базе она превратилась бы в редактируемые данные, которые никто не
    редактирует.
    """
    __tablename__ = "goal_checklist"
    goal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CardChecklist(Base):
    """Именованный чек-лист карточки — как в Trello: у карточки их сколько
    угодно, у каждого своё имя и свой процент.

    Заменяет подзадачи (Card.parent_card_id): два похожих механизма рядом —
    это ровно та путаница, из-за которой раздел и переделывался.
    """
    __tablename__ = "card_checklists"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChecklistItem(Base):
    """Пункт чек-листа. Может превратиться в карточку на доске.

    generated_card_id уникален: из одного пункта не должно расти две карточки,
    иначе связь «пункт ↔ задача» перестаёт быть однозначной. SET NULL, а не
    CASCADE — удалил задачу, пункт остаётся и снова становится обычным.
    """
    __tablename__ = "checklist_items"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    checklist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("card_checklists.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(default=False, server_default="false")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    generated_card_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("cards.id", ondelete="SET NULL"), nullable=True, unique=True)
