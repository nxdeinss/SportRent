import os
import threading

from uuid import uuid5, NAMESPACE_URL

import httpx

from services.common.errors import ProblemError
from services.rental import repository


CATALOG_URL = os.getenv(
    "CATALOG_URL",
    "http://localhost:8001"
)

PAYMENT_URL = os.getenv(
    "PAYMENT_URL",
    "http://localhost:8002"
)

# Учебная реализация: один процесс Rental Service.
operation_lock = threading.RLock()


def operation_key(rental_id, operation):
    return str(uuid5(
        NAMESPACE_URL,
        f"{rental_id}:{operation}"
    ))


def request_service(
    method,
    url,
    payload=None,
    key=None
):
    headers = {}

    if key is not None:
        headers["Idempotency-Key"] = key

    try:
        response = httpx.request(
            method,
            url,
            json=payload,
            headers=headers,
            timeout=5.0
        )

    except httpx.RequestError as exc:
        raise ProblemError(
            503,
            "Service unavailable",
            str(exc)
        ) from exc

    if response.status_code >= 400:

        try:
            error = response.json()
        except ValueError:
            error = {}

        raise ProblemError(
            response.status_code,
            error.get("title", "Service error"),
            error.get("detail", response.text)
        )

    if response.status_code == 204:
        return None

    return response.json()


def reserve_equipment(rental):
    return request_service(
        "POST",
        f"{CATALOG_URL}/internal/v1/reservations",
        payload={
            "equipmentId": rental["equipmentId"],
            "rentalId": rental["id"]
        },
        key=operation_key(
            rental["id"], "reserve"
        )
    )


def release_equipment(rental):
    reservation_id = rental["reservationId"]

    if reservation_id is None:
        return

    request_service(
        "DELETE",
        f"{CATALOG_URL}/internal/v1/reservations/"
        f"{reservation_id}",
        key=operation_key(
            rental["id"], "release"
        )
    )


def create_payment(rental, simulate_failure):
    return request_service(
        "POST",
        f"{PAYMENT_URL}/internal/v1/payments",
        payload={
            "rentalId": rental["id"],
            "amount": rental["totalAmount"],
            "currency": "RUB",
            "simulateFailure": simulate_failure
        },
        key=operation_key(
            rental["id"], "payment"
        )
    )


def refund_payment(rental):
    if rental["paymentId"] is None:
        return

    request_service(
        "POST",
        f"{PAYMENT_URL}/internal/v1/refunds",
        payload={
            "paymentId": rental["paymentId"],
            "amount": rental["totalAmount"]
        },
        key=operation_key(
            rental["id"], "refund"
        )
    )


def start_rental(payload, key):
    with operation_lock:

        saved = repository.find_saved(
            "create_rental",
            key,
            payload
        )

        if saved is not None:
            rental = repository.get_rental(saved["id"])

            if rental["status"] != "PENDING_PAYMENT":
                return saved

        else:
            equipment = request_service(
                "GET",
                f"{CATALOG_URL}/internal/v1/equipment/"
                f"{payload['equipmentId']}"
            )

            if not equipment["available"]:
                raise ProblemError(
                    409,
                    "Equipment unavailable",
                    "Equipment is already reserved"
                )

            amount = equipment["price"] * payload["days"]

            rental_id = operation_key(
                key, "rental"
            )

            saved = repository.create_rental(
                rental_id,
                payload,
                amount,
                key
            )

            rental = repository.get_rental(saved["id"])

        rental_id = rental["id"]

        if rental["reservationId"] is None:

            try:
                reservation = reserve_equipment(rental)

            except ProblemError as exc:

                if exc.status in (404, 409):
                    repository.change_status(
                        rental_id,
                        "PENDING_PAYMENT",
                        "CANCELLED",
                        "rental.cancelled"
                    )

                raise

            repository.set_reservation(
                rental_id,
                reservation["id"]
            )

        rental = repository.get_rental(rental_id)

        if rental["paymentId"] is None:

            payment = create_payment(
                rental,
                payload["simulateFailure"]
            )

            repository.set_payment(
                rental_id,
                payment["id"]
            )

        return saved


def handle_payment_event(event):
    with operation_lock:

        event_id = event["eventId"]

        if repository.is_event_processed(event_id):
            return

        event_type = event["eventType"]
        payload = event["payload"]
        rental_id = payload["rentalId"]

        rental = repository.get_rental(rental_id)

        if rental["paymentId"] is None:
            repository.set_payment(
                rental_id,
                payload["paymentId"]
            )

        if event_type == "payment.completed":

            repository.change_status(
                rental_id,
                "PENDING_PAYMENT",
                "CONFIRMED",
                "rental.confirmed",
                event_id=event_id
            )

        elif event_type == "payment.failed":

            if rental["status"] == "PENDING_PAYMENT":

                repository.change_status(
                    rental_id,
                    "PENDING_PAYMENT",
                    "CANCELLING"
                )

            rental = repository.get_rental(rental_id)

            release_equipment(rental)

            repository.change_status(
                rental_id,
                "CANCELLING",
                "CANCELLED",
                "rental.cancelled",
                event_id=event_id
            )


def cancel_rental(rental_id, key):
    with operation_lock:

        payload = {"rentalId": rental_id}

        saved = repository.find_saved(
            "cancel_rental", key, payload
        )

        if saved is not None:
            return saved

        rental = repository.get_rental(rental_id)

        if rental["status"] == "CONFIRMED":

            repository.change_status(
                rental_id,
                "CONFIRMED",
                "CANCELLING"
            )

        elif rental["status"] != "CANCELLING":
            raise ProblemError(
                409,
                "Cancellation unavailable",
                "Only confirmed rentals can be cancelled"
            )

        rental = repository.get_rental(rental_id)

        # Не выполняем возврат для отклонённого платежа.
        if rental["paymentId"] is not None:

            payment = request_service(
                "GET",
                f"{PAYMENT_URL}/internal/v1/payments/"
                f"{rental['paymentId']}"
            )

            if payment["status"] not in (
                "COMPLETED", "REFUNDED"
            ):
                raise ProblemError(
                    409,
                    "Cancellation unavailable",
                    "Payment is not completed"
                )

            if payment["status"] == "COMPLETED":
                refund_payment(rental)

        release_equipment(rental)

        return repository.change_status(
            rental_id,
            "CANCELLING",
            "CANCELLED",
            "rental.cancelled",
            operation="cancel_rental",
            key=key,
            payload=payload
        )


def issue_rental(rental_id, key):
    with operation_lock:

        return repository.change_status(
            rental_id,
            "CONFIRMED",
            "ACTIVE",
            operation="issue_rental",
            key=key,
            payload={"rentalId": rental_id}
        )


def return_rental(rental_id, key):
    with operation_lock:

        payload = {"rentalId": rental_id}

        saved = repository.find_saved(
            "return_rental", key, payload
        )

        if saved is not None:
            return saved

        rental = repository.get_rental(rental_id)

        if rental["status"] != "ACTIVE":
            raise ProblemError(
                409,
                "Return unavailable",
                "Rental must be active"
            )

        release_equipment(rental)

        return repository.change_status(
            rental_id,
            "ACTIVE",
            "COMPLETED",
            "rental.completed",
            operation="return_rental",
            key=key,
            payload=payload
        )