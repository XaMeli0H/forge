import uuid
from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_serializer

from app import tx_roles


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    currency: str
    kind: str
    is_active: bool
    parent_account_id: uuid.UUID | None
    target_minor: int | None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    icon: str
    parent_id: uuid.UUID | None
    kind: str


class TxIn(BaseModel):
    account_id: uuid.UUID
    amount_minor: int
    occurred_at: datetime
    merchant: str = ""
    note: str = ""
    category_id: uuid.UUID | None = None


class TxPatch(BaseModel):
    amount_minor: int | None = None
    occurred_at: datetime | None = None
    merchant: str | None = None
    note: str | None = None
    category_id: uuid.UUID | None = None


class TxOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    account_id: uuid.UUID
    amount_minor: int
    currency: str
    amount_base_minor: int
    occurred_at: datetime
    merchant: str
    note: str
    category_id: uuid.UUID | None
    source: str
    status: str
    kind: str
    debt_id: uuid.UUID | None
    offsets_transaction_id: uuid.UUID | None = None
    is_debt_issue: bool = False
    matched_transaction_id: uuid.UUID | None = None

    @computed_field
    @property
    def role(self) -> str | None:
        return tx_roles.role_of(kind=self.kind, is_debt_issue=self.is_debt_issue,
                                has_pair=self.matched_transaction_id is not None)


class DebtIn(BaseModel):
    direction: str
    counterparty: str
    amount_minor: int = Field(gt=0)
    currency: str
    issued_at: date
    due_date: date | None = None
    note: str = ""
    account_id: uuid.UUID | None = None


class DebtPatch(BaseModel):
    counterparty: str | None = None
    due_date: date | None = None
    note: str | None = None
    status: str | None = None


class DebtOut(BaseModel):
    id: uuid.UUID
    direction: str
    counterparty: str
    amount_minor: int
    currency: str
    issued_at: date
    due_date: date | None
    status: str
    note: str
    repaid_minor: int
    closed_manually: bool = False
    account_id: str | None
    account_name: str | None


class PocketIn(BaseModel):
    name: str
    parent_account_id: uuid.UUID
    target_minor: int | None = None


class PocketPatch(BaseModel):
    name: str | None = None
    target_minor: int | None = None


class PocketOut(BaseModel):
    id: uuid.UUID
    name: str
    balance_minor: int
    target_minor: int | None


class AdjustIn(BaseModel):
    actual_balance_minor: int


class CalibrateItem(BaseModel):
    account_id: uuid.UUID
    actual_balance_minor: int


class CalibrateIn(BaseModel):
    items: list[CalibrateItem] = Field(min_length=1)


class LoginIn(BaseModel):
    user: str
    password: str


class LinkDebtIn(BaseModel):
    debt_id: uuid.UUID


class TxRoleIn(BaseModel):
    role: str
    debt_id: uuid.UUID | None = None
    offsets_transaction_id: uuid.UUID | None = None


class AttributeIn(BaseModel):
    pocket_id: uuid.UUID


class InvestmentIn(BaseModel):
    kind: str
    name: str
    currency: str = "USD"
    ticker: str | None = None
    quantity: Decimal | None = None
    cost_minor: int = 0
    value_minor: int = 0
    alert_price_minor: int | None = None
    note: str = ""


class InvestmentPatch(BaseModel):
    name: str | None = None
    ticker: str | None = None
    quantity: Decimal | None = None
    cost_minor: int | None = None
    value_minor: int | None = None
    alert_price_minor: int | None = None
    is_active: bool | None = None
    note: str | None = None


class CaseImportRow(BaseModel):
    name: str
    priceBuy: float
    quantity: int


class CaseImportIn(BaseModel):
    rows: list[CaseImportRow] = Field(min_length=1)
    currency: str = "USD"


class GoalFilterIn(BaseModel):
    """Фильтр 4 вопросов (§4.4): цель, не прошедшая его без сознательного
    override, — чужая игра, а не своя."""
    has_score: bool = True
    long_horizon: bool = True
    matches_values: bool = True
    uses_top_talents: bool = True
    override_conscious: bool = False

    def failed(self) -> list[str]:
        return [name for name in
                ("has_score", "long_horizon", "matches_values", "uses_top_talents")
                if not getattr(self, name)]


class GoalIn(BaseModel):
    title: str = Field(min_length=1)
    sphere: str = ""
    year_vision: str = Field(min_length=1)
    quarter_milestone: str = ""
    week_target: str = ""
    alt_paths: list[str] = Field(default_factory=list)
    metric_id: uuid.UUID | None = None
    # Колонка, в которой появится карточка цели. Не обязательна: без неё
    # карточка ложится в первую рабочую колонку первой доски — выбор очевиден,
    # пока доска одна, и требовать его значило бы плодить 400 на ровном месте.
    column_id: uuid.UUID | None = None
    filter: GoalFilterIn = Field(default_factory=GoalFilterIn)
    # Финансовая часть — только для целей-накоплений; не у каждой цели
    # каскада есть денежный таргет (например, «пробежать полумарафон»).
    target_minor: int | None = Field(default=None, gt=0)
    currency: str = "EUR"
    due_date: date | None = None
    pocket_id: uuid.UUID | None = None
    saved_minor: int = 0
    note: str = ""


class GoalPatch(BaseModel):
    title: str | None = None
    sphere: str | None = None
    year_vision: str | None = None
    quarter_milestone: str | None = None
    week_target: str | None = None
    alt_paths: list[str] | None = None
    metric_id: uuid.UUID | None = None
    filter: GoalFilterIn | None = None
    target_minor: int | None = Field(default=None, gt=0)
    due_date: date | None = None
    pocket_id: uuid.UUID | None = None
    saved_minor: int | None = None
    status: str | None = None
    note: str | None = None
    # Поля проработки (§ чек-лист из 17 пунктов). start_date и review_rule
    # обнуляемы: присланный null — это «убрать», а не «не трогать».
    start_date: date | None = None
    pinned: bool | None = None
    review_rule: str | None = None
    review_until: date | None = None


class GoalChecklistItemOut(BaseModel):
    key: str
    done: bool
    note: str


class ChecklistPatch(BaseModel):
    note: str | None = None
    acknowledged: bool | None = None


class GoalOut(BaseModel):
    id: uuid.UUID
    title: str
    target_minor: int | None
    currency: str
    due_date: date | None
    pocket_id: uuid.UUID | None
    pocket_name: str | None
    saved_minor: int          # баланс копилки, если привязана; иначе ручное значение
    status: str
    note: str
    pct: int | None
    remaining_minor: int | None
    days_left: int | None
    sphere: str
    year_vision: str
    quarter_milestone: str
    week_target: str
    alt_paths: list[str]
    out_of_filter: bool
    stale: bool
    # Поштучные ответы фильтра 4 вопросов — нужны фронту, чтобы дать
    # пересмотреть их при редактировании (форма иначе не знает, что показать
    # в тумблерах). out_of_filter выше остаётся агрегатом для карточки;
    # эти пять полей — источник истины для формы редактирования.
    filter_has_score: bool
    filter_long_horizon: bool
    filter_matches_values: bool
    filter_uses_top_talents: bool
    filter_override_conscious: bool
    # Привязанная метрика: экран цели показывает её счёт, и ею же отмечается
    # пункт «Measurable» в проработке.
    metric_id: uuid.UUID | None
    metric_title: str | None
    # Проработка цели по 17 пунктам. Прогресс считается на сервере: авто-условия
    # смотрят в поля цели, и повторять эту логику на клиенте — верный способ
    # однажды показать «8 из 17» там, где на самом деле семь.
    start_date: date | None
    pinned: bool
    review_rule: str | None
    review_next_on: date | None
    review_until: date | None
    review_due: bool
    # Эффективность цели = качество её заполнения по 17 пунктам.
    card_id: uuid.UUID | None
    effectiveness_done: int
    effectiveness_total: int
    effectiveness_pct: int
    effectiveness: list[GoalChecklistItemOut]


class NoteIn(BaseModel):
    title: str = ""
    body: str = ""


class NotePatch(BaseModel):
    title: str | None = None
    body: str | None = None


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    body: str
    created_at: datetime
    updated_at: datetime


class InvestmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    name: str
    currency: str
    ticker: str | None
    quantity: Decimal | None
    cost_minor: int
    unit_price_minor: int | None
    value_minor: int
    price_source: str
    last_priced_at: datetime | None
    alert_price_minor: int | None
    is_active: bool
    note: str

    @field_serializer("quantity")
    def _ser_quantity(self, q: Decimal | None) -> float | None:
        # Pydantic v2 по умолчанию отдаёт Decimal JSON-строкой ("3.5") — фронт
        # ждёт число (quantity — количество, не деньги; float здесь допустим).
        return float(q) if q is not None else None


class MoveIn(BaseModel):
    """Ход дня заводится либо из карточки доски (card_id — заголовок и цель
    берутся оттуда), либо руками по цели (goal_id + title)."""
    card_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    title: str = ""


class ObligationIn(BaseModel):
    title: str = Field(min_length=1)
    force: bool = False


class MerchantRuleOut(BaseModel):
    """Правило «получатель → категория», обученное при импорте. Имя категории
    отдаём готовым (джойн на бэке), чтобы фронт не делал второй запрос."""
    id: uuid.UUID
    merchant_norm: str
    category_id: uuid.UUID
    category_name: str
    created_at: datetime


class MetricIn(BaseModel):
    """Ручная метрика. Значения приходят строками, как и в MetricPatch:
    Numeric(18,4) в БД, и float по дороге терял бы точность."""
    title: str
    unit: str = ""
    direction: str = "higher_wins"
    rival_kind: str = "target"
    rival_label: str = ""
    rival_value: str | None = None
    my_value: str | None = None


class MetricPatch(BaseModel):
    title: str | None = None
    my_value: str | None = None
    rival_label: str | None = None
    rival_value: str | None = None
    # Только для ручных метрик: у авто-метрики единицу и направление задаёт
    # её расчёт, и правка сделала бы карточку враньём.
    unit: str | None = None
    direction: str | None = None
    is_active: bool | None = None


# --- Канбан-доски -----------------------------------------------------------
# Наружу архив — булев флаг, в базе — отметка времени archived_at: интерфейсу
# дата не нужна, а точное время выручает при разборе «куда делась доска».

class BoardIn(BaseModel):
    name: str


class BoardPatch(BaseModel):
    name: str | None = None
    sort_order: int | None = None
    archived: bool | None = None


class BoardOut(BaseModel):
    id: uuid.UUID
    name: str
    sort_order: int
    archived: bool


class ColumnIn(BaseModel):
    name: str
    color: str = ""
    wip_limit: int | None = Field(default=None, gt=0)
    is_done: bool = False


class ColumnPatch(BaseModel):
    name: str | None = None
    color: str | None = None
    wip_limit: int | None = Field(default=None, gt=0)
    is_done: bool | None = None
    archived: bool | None = None


class ColumnMoveIn(BaseModel):
    to_index: int


class LabelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    color: str


class CardBriefOut(BaseModel):
    """Карточка в том виде, в каком она нужна доске: без описания и истории,
    зато со всеми счётчиками для строки бейджей."""
    id: uuid.UUID
    column_id: uuid.UUID
    title: str
    due_date: date | None
    start_date: date | None
    priority: str
    done: bool
    sort_order: int
    # Повторяющуюся карточку иначе не отличить от обычной, а это меняет смысл
    # её закрытия: она вернётся.
    repeats: bool
    labels: list[LabelOut]
    checklist_done: int
    checklist_total: int
    comment_count: int
    attachment_count: int
    # goal_id — какой цели карточка служит, own_goal_id — какой целью она
    # является. Доске нужны оба: по паре видно, что задача стоит под своей
    # целью в этой же колонке, и её можно отбить отступом.
    goal_id: uuid.UUID | None
    goal_title: str | None
    is_goal: bool
    own_goal_id: uuid.UUID | None
    effectiveness_pct: int | None


class ColumnOut(BaseModel):
    id: uuid.UUID
    board_id: uuid.UUID
    name: str
    color: str
    sort_order: int
    wip_limit: int | None
    is_done: bool
    archived: bool
    card_count: int
    # Мягкий лимит: превышение подсвечивается, но переносить не запрещает.
    over_limit: bool
    cards: list[CardBriefOut]


class BoardFullOut(BoardOut):
    columns: list[ColumnOut]


class CardIn(BaseModel):
    column_id: uuid.UUID
    title: str
    description: str = ""
    priority: str = "none"
    start_date: date | None = None
    due_date: date | None = None
    repeat_rule: str | None = None
    repeat_until: date | None = None


class CardPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: str | None = None
    start_date: date | None = None
    due_date: date | None = None
    repeat_rule: str | None = None
    repeat_until: date | None = None
    archived: bool | None = None


class CardMoveIn(BaseModel):
    to_column_id: uuid.UUID
    to_index: int


class ChecklistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    text: str
    done: bool
    sort_order: int
    # Карточка, рождённая из этого пункта, если он уже превращён в задачу.
    generated_card_id: uuid.UUID | None


class ChecklistOut(BaseModel):
    id: uuid.UUID
    name: str
    sort_order: int
    done: int
    total: int
    items: list[ChecklistItemOut]


class CardOut(BaseModel):
    id: uuid.UUID
    column_id: uuid.UUID
    # goal_id — какой цели карточка служит; own_goal_id — какой целью она
    # является. Разные вопросы, поэтому разные поля.
    goal_id: uuid.UUID | None
    own_goal_id: uuid.UUID | None
    is_goal: bool
    board_id: uuid.UUID | None
    board_name: str | None
    goal_id: uuid.UUID | None
    goal_title: str | None
    title: str
    description: str
    priority: str
    start_date: date | None
    due_date: date | None
    done: bool
    done_at: datetime | None
    sort_order: int
    repeat_rule: str | None
    repeat_until: date | None
    archived: bool
    labels: list[LabelOut]
    checklists: list[ChecklistOut]
    comment_count: int
    attachment_count: int
    created_at: datetime
    updated_at: datetime


class LabelIn(BaseModel):
    name: str
    color: str = ""


class LabelPatch(BaseModel):
    name: str | None = None
    color: str | None = None
    sort_order: int | None = None


class CardSearchOut(CardBriefOut):
    """Карточка в плоском списке: к бейджам доски добавлен путь — доска, цель
    и колонка, — иначе в общем списке непонятно, откуда карточка."""
    board_id: uuid.UUID
    board_name: str
    column_name: str
    done: bool
    archived: bool


class CommentIn(BaseModel):
    body: str


class CommentPatch(BaseModel):
    body: str


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    card_id: uuid.UUID
    body: str
    created_at: datetime
    updated_at: datetime


class CardEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    payload: dict
    created_at: datetime


class CardActivityOut(BaseModel):
    """Комментарии от старых к новым (их читают как переписку), события —
    от новых к старым (там интересно последнее)."""
    comments: list[CommentOut]
    events: list[CardEventOut]


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    card_id: uuid.UUID
    filename: str
    mime: str
    size_bytes: int
    created_at: datetime


class GoalTaskIn(BaseModel):
    title: str


class ChecklistIn(BaseModel):
    name: str


class ChecklistPatchIn(BaseModel):
    name: str | None = None
    sort_order: int | None = None


class ItemIn(BaseModel):
    text: str


class ItemPatch(BaseModel):
    text: str | None = None
    done: bool | None = None
    sort_order: int | None = None
