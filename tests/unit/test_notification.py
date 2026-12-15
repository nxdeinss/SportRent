from uuid import uuid4
from datetime import datetime, timezone

import pytest

from services.common.errors import ProblemError


def create_event(event_type="rental.confirmed"):

    rental_id = str(uuid4())

    statuses = {
        "rental.confirmed": "CONFIRMED",
        "rental.cancelled": "CANCELLED",
        "rental.completed": "COMPLETED"
    }

    return {
        "eventId": str(uuid4()),
        "eventType": event_type,
        "schemaVersion": 1,
        "occurredAt": datetime.now(
            timezone.utc
        ).isoformat(),
        "correlationId": rental_id,
        "payload": {
            "rentalId": rental_id,
            "customer": "client-1",
            "equipmentId": 1,
            "status": statuses[event_type]
        }
    }


@pytest.mark.parametrize(
    "event_type, expected_message",
    [
        ("rental.confirmed", "Аренда подтверждена"),
        ("rental.cancelled", "Аренда отменена"),
        ("rental.completed", "Аренда завершена")
    ]
)
def test_create_notification(
    notification_repo,
    event_type,
    expected_message
):

    result = notification_repo.create_notification(
        create_event(event_type)
    )

    assert result["message"] == expected_message

    assert result["status"] == "SENT"


def test_duplicate_notification(notification_repo):

    event = create_event()

    first = notification_repo.create_notification(event)

    second = notification_repo.create_notification(event)

    assert first["id"] == second["id"]

    result = notification_repo.list_notifications(
        1, 20
    )

    assert result["total"] == 1


def test_get_notification(notification_repo):

    notification = notification_repo.create_notification(
        create_event()
    )

    result = notification_repo.get_notification(
        notification["id"]
    )

    assert result["id"] == notification["id"]


def test_notification_not_found(notification_repo):

    with pytest.raises(ProblemError) as error:

        notification_repo.get_notification(
            str(uuid4())
        )

    assert error.value.status == 404