from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class Notification(BaseModel):
    id: UUID
    rentalId: UUID
    recipient: str
    message: str
    status: Literal["SENT", "FAILED"]


class NotificationPage(BaseModel):
    items: list[Notification]
    page: int
    size: int
    total: int