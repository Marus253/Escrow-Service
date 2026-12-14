from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

Currency = Literal["USD", "CDF"]
MAX_MINOR_UNITS = 9_223_372_036_854_775_807


class BalanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    currency: Currency
    available_minor: int
    locked_minor: int


class DemoCreditCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    currency: Currency
    amount_minor: StrictInt = Field(gt=0, le=MAX_MINOR_UNITS)


class TransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    seller_id: StrictInt = Field(gt=0)
    currency: Currency
    amount_minor: StrictInt = Field(gt=0, le=MAX_MINOR_UNITS)


class DeliveryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reference: str = Field(min_length=1, max_length=255)
    proof: str | None = Field(default=None, max_length=2_000)

    @field_validator("reference", "proof", mode="before")
    @classmethod
    def strip_delivery_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class DisputeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str = Field(min_length=10, max_length=2_000)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    buyer_id: int
    seller_id: int
    mediator_id: int | None
    currency: Currency
    amount_minor: int
    status: Literal[
        "CREATED",
        "FUNDED",
        "DELIVERED",
        "DISPUTED",
        "RELEASED",
        "REFUNDED",
        "CANCELLED",
    ]
    delivery_reference: str | None
    delivery_proof: str | None
    dispute_reason: str | None
    resolution_reason: str | None
    created_at: datetime
    updated_at: datetime


class DisputeResolution(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    decision: Literal["RELEASE", "REFUND"]
    reason: str = Field(min_length=10, max_length=2_000)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    details: dict[str, object]
    balance_id: int | None
    user_id: int | None
    transaction_id: int | None
    created_at: datetime
