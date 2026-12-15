
from uuid import UUID

from pydantic import BaseModel, Field


class EquipmentCreate(BaseModel):
    name: str
    price: int = Field(ge=1)


class Equipment(EquipmentCreate):
    id: int
    available: bool


class EquipmentPage(BaseModel):
    items: list[Equipment]
    page: int
    size: int
    total: int


class ReservationCreate(BaseModel):
    equipmentId: int = Field(ge=1)
    rentalId: UUID


class Reservation(ReservationCreate):
    id: UUID
