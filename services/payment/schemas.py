from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class PaymentCreate(BaseModel):
    rentalId: UUID
    amount: int = Field(ge=1)
    currency: Literal["RUB"] = "RUB"
    simulateFailure: bool = False


class Payment(BaseModel):
    id: UUID
    rentalId: UUID
    amount: int
    currency: Literal["RUB"]
    status: Literal[
        "PENDING",
        "COMPLETED",
        "FAILED",
        "REFUNDED"
    ]


class RefundCreate(BaseModel):
    paymentId: UUID
    amount: int = Field(ge=1)


class Refund(RefundCreate):
    id: UUID