from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


RentalStatus = Literal[
    "PENDING_PAYMENT",
    "CONFIRMED",
    "CANCELLING",
    "CANCELLED",
    "ACTIVE",
    "COMPLETED"
]


class RentalCreate(BaseModel):
    equipmentId: int = Field(ge=1)
    customer: str = Field(min_length=1)
    days: int = Field(ge=1, le=365)
    simulateFailure: bool = False


class Rental(BaseModel):
    id: UUID
    equipmentId: int
    customer: str
    days: int
    totalAmount: int
    currency: Literal["RUB"] = "RUB"
    status: RentalStatus
    reservationId: UUID | None = None
    paymentId: UUID | None = None


class RentalPage(BaseModel):
    items: list[Rental]
    page: int
    size: int
    total: int