import logging
import os
import threading

from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI, Query

from services.common.errors import (
    register_error_handlers
)

from services.common.broker import consume_events

from services.notification import repository

from services.notification.schemas import (
    Notification,
    NotificationPage
)


logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(
    "notification-service"
)


def handle_rental_event(event):

    notification = repository.create_notification(
        event
    )

    logger.info(
        "Notification processed: %s | %s | %s",
        notification["id"],
        notification["recipient"],
        notification["message"]
    )


@asynccontextmanager
async def lifespan(app: FastAPI):

    repository.initialize_database()

    stop_event = threading.Event()

    worker = None

    if os.getenv(
        "BROKER_ENABLED", "true"
    ).lower() == "true":

        worker = threading.Thread(
            target=consume_events,
            args=(
                "notification.rental-events",
                [
                    "rental.confirmed",
                    "rental.cancelled",
                    "rental.completed"
                ],
                handle_rental_event,
                stop_event
            ),
            daemon=True
        )

        worker.start()

    logger.info("Notification Service started")

    try:
        yield

    finally:

        stop_event.set()

        if worker is not None:
            worker.join(timeout=10)

        logger.info("Notification Service stopped")


app = FastAPI(
    title="Notification Service",
    version="1.0.0",
    lifespan=lifespan
)

register_error_handlers(app)


@app.get(
    "/api/v1/notifications",
    response_model=NotificationPage,
    tags=["public"]
)
def list_notifications(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100)
):
    return repository.list_notifications(
        page,
        size
    )


@app.get(
    "/api/v1/notifications/{id}",
    response_model=Notification,
    tags=["public"]
)
def get_notification(id: UUID):

    return repository.get_notification(
        str(id)
    )


@app.get(
    "/health",
    tags=["infrastructure"]
)
def health():

    return {
        "service": "notification-service",
        "status": "ok"
    }