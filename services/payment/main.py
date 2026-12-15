import logging
import os
import threading

from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header

from services.common.errors import register_error_handlers
from services.common.broker import publish_event

from services.payment import repository

from services.payment.schemas import (
    Payment,
    PaymentCreate,
    Refund,
    RefundCreate
)


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("payment-service")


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
    worker = None

    if os.getenv("BROKER_ENABLED", "true").lower() == "true":

        worker = threading.Thread(
            target=outbox_worker,
            args=(stop_event,),
            daemon=True
        )

        worker.start()

    logger.info("Payment Service started")

    try:
        yield

    finally:
        stop_event.set()

        if worker is not None:
            worker.join(timeout=10)

        logger.info("Payment Service stopped")


app = FastAPI(
    title="Payment Service",
    version="1.0.0",
    lifespan=lifespan
)

register_error_handlers(app)


IdempotencyKey = Annotated[
    UUID,
    Header(alias="Idempotency-Key")
]


@app.post(
    "/internal/v1/payments",
    response_model=Payment,
    status_code=201,
    tags=["internal"]
)
def create_payment(
    data: PaymentCreate,
    key: IdempotencyKey
):
    return repository.create_payment(
        data.model_dump(mode="json"),
        str(key)
    )


@app.get(
    "/internal/v1/payments/{id}",
    response_model=Payment,
    tags=["internal"]
)
def get_payment(id: UUID):
    return repository.get_payment(str(id))


@app.post(
    "/internal/v1/refunds",
    response_model=Refund,
    status_code=201,
    tags=["internal"]
)
def create_refund(
    data: RefundCreate,
    key: IdempotencyKey
):
    return repository.create_refund(
        data.model_dump(mode="json"),
        str(key)
    )


@app.get(
    "/health",
    tags=["infrastructure"]
)
def health():
    return {
        "service": "payment-service",
        "status": "ok"
    }