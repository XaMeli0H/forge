import uuid
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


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


class LinkDebtIn(BaseModel):
    debt_id: uuid.UUID


class AttributeIn(BaseModel):
    pocket_id: uuid.UUID
