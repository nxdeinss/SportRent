
import logging

from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import (
    FastAPI,
    Header,
    Path,
    Query,
    Response
)

from services.common.errors import register_error_handlers

from services.catalog import repository

from services.catalog.schemas import (
    Equipment,
    EquipmentCreate,
    EquipmentPage,
    Reservation,
    ReservationCreate
)


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("catalog-service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    repository.initialize_database()
    logger.info("Catalog Service started")

    yield

    logger.info("Catalog Service stopped")


app = FastAPI(
    title="Catalog Service",
    version="1.0.0",
    lifespan=lifespan
)

register_error_handlers(app)


IdempotencyKey = Annotated[
    UUID,
    Header(alias="Idempotency-Key")
]


@app.get(
    "/api/v1/equipment",
    response_model=EquipmentPage,
    tags=["public"]
)
def list_equipment(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100)
):
    return repository.list_equipment(page, size)


@app.post(
    "/api/v1/equipment",
    response_model=Equipment,
    status_code=201,
    tags=["public"]
)
def create_equipment(
    data: EquipmentCreate,
    key: IdempotencyKey
):
    return repository.create_equipment(
        data.model_dump(mode="json"),
        str(key)
    )


@app.get(
    "/internal/v1/equipment/{id}",
    response_model=Equipment,
    tags=["internal"]
)
def get_equipment(
    id: int = Path(ge=1)
):
    return repository.get_equipment(id)


@app.post(
    "/internal/v1/reservations",
    response_model=Reservation,
    status_code=201,
    tags=["internal"]
)
def create_reservation(
    data: ReservationCreate,
    key: IdempotencyKey
):
    result = repository.create_reservation(
        data.model_dump(mode="json"),
        str(key)
    )

    logger.info(
        "Reservation created: %s",
        result["id"]
    )

    return result


@app.delete(
    "/internal/v1/reservations/{id}",
    status_code=204,
    tags=["internal"]
)
def release_reservation(
    id: UUID,
    key: IdempotencyKey
):
    repository.release_reservation(
        str(id),
        str(key)
    )

    logger.info(
        "Reservation released: %s",
        id
    )

    return Response(status_code=204)


@app.get(
    "/health",
    tags=["infrastructure"]
)
def health():
    return {
        "service": "catalog-service",
        "status": "ok"
    }
