import logging
import os
import threading

from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header, Query

from services.common.errors import (
    register_error_handlers
)

from services.common.broker import (
    publish_event,
    consume_events
)

from services.rental import repository, saga

from services.rental.schemas import (
    Rental,
    RentalCreate,
    RentalPage
)


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("rental-service")


def outbox_worker(stop_event):

    while not stop_event.is_set():

        try:
            events = repository.get_pending_events()

            for event in events:

                publish_event(
                    event["eventType"],
                    event["body"]
                )

                repository.mark_event_published(
                    event["eventId"]
                )

                logger.info(
                    "Event published: %s",
                    event["eventType"]
                )

        except Exception as exc:

            logger.warning(
                "Outbox publishing failed: %s",
                exc
            )

        stop_event.wait(2)


@asynccontextmanager
async def lifespan(app: FastAPI):

    repository.initialize_database()

    stop_event = threading.Event()

    workers = []

    if os.getenv(
        "BROKER_ENABLED", "true"
    ).lower() == "true":

        workers = [
            threading.Thread(
                target=outbox_worker,
                args=(stop_event,),
                daemon=True
            ),
            threading.Thread(
                target=consume_events,
                args=(
                    "rental.payment-events",
                    [
                        "payment.completed",
                        "payment.failed"
                    ],
                    saga.handle_payment_event,
                    stop_event
                ),
                daemon=True
            )
        ]

        for worker in workers:
            worker.start()

    logger.info("Rental Service started")

    try:
        yield

    finally:
        stop_event.set()

        for worker in workers:
            worker.join(timeout=10)

        logger.info("Rental Service stopped")


app = FastAPI(
    title="Rental Service",
    version="1.0.0",
    lifespan=lifespan
)

register_error_handlers(app)


IdempotencyKey = Annotated[
    UUID,
    Header(alias="Idempotency-Key")
]


@app.get(
    "/api/v1/rentals",
    response_model=RentalPage,
    tags=["public"]
)
def list_rentals(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100)
):
    return repository.list_rentals(page, size)


@app.post(
    "/api/v1/rentals",
    response_model=Rental,
    status_code=201,
    tags=["public"]
)
def create_rental(
    data: RentalCreate,
    key: IdempotencyKey
):
    return saga.start_rental(
        data.model_dump(mode="json"),
        str(key)
    )


@app.get(
    "/api/v1/rentals/{id}",
    response_model=Rental,
    tags=["public"]
)
def get_rental(id: UUID):
    return repository.get_rental(str(id))


@app.post(
    "/api/v1/rentals/{id}/cancel",
    response_model=Rental,
    tags=["public"]
)
def cancel_rental(
    id: UUID,
    key: IdempotencyKey
):
    return saga.cancel_rental(
        str(id),
        str(key)
    )


@app.post(
    "/api/v1/rentals/{id}/issue",
    response_model=Rental,
    tags=["public"]
)
def issue_rental(
    id: UUID,
    key: IdempotencyKey
):
    return saga.issue_rental(
        str(id),
        str(key)
    )


@app.post(
    "/api/v1/rentals/{id}/return",
    response_model=Rental,
    tags=["public"]
)
def return_rental(
    id: UUID,
    key: IdempotencyKey
):
    return saga.return_rental(
        str(id),
        str(key)
    )


@app.get(
    "/health",
    tags=["infrastructure"]
)
def health():
    return {
        "service": "rental-service",
        "status": "ok"
    }