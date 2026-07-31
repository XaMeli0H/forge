import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    currency: str
    kind: str
    is_active: bool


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
