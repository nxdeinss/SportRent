from uuid import uuid4

import pytest

from services.common.errors import ProblemError


def create_test_rental(repository):

    return repository.create_rental(
        str(uuid4()),
        {
            "equipmentId": 1,
            "customer": "client-1",
            "days": 2,
            "simulateFailure": False
        },
        1600,
        str(uuid4())
    )


def test_create_rental(rental_repo):

    rental = create_test_rental(rental_repo)

    assert rental["status"] == "PENDING_PAYMENT"
    assert rental["totalAmount"] == 1600
    assert rental["days"] == 2


def test_confirm_rental(rental_repo):

    rental = create_test_rental(rental_repo)

    result = rental_repo.change_status(
        rental["id"],
        "PENDING_PAYMENT",
        "CONFIRMED",
        "rental.confirmed"
    )

    assert result["status"] == "CONFIRMED"


def test_cancel_rental(rental_repo):

    rental = create_test_rental(rental_repo)

    rental_repo.change_status(
        rental["id"],
        "PENDING_PAYMENT",
        "CANCELLING"
    )

    result = rental_repo.change_status(
        rental["id"],
        "CANCELLING",
        "CANCELLED",
        "rental.cancelled"
    )

    assert result["status"] == "CANCELLED"


def test_invalid_status_transition(rental_repo):

    rental = create_test_rental(rental_repo)

    with pytest.raises(ProblemError) as error:

        rental_repo.change_status(
            rental["id"],
            "CONFIRMED",
            "ACTIVE"
        )

    assert error.value.status == 409


def test_rental_outbox(rental_repo):

    rental = create_test_rental(rental_repo)

    rental_repo.change_status(
        rental["id"],
        "PENDING_PAYMENT",
        "CONFIRMED",
        "rental.confirmed"
    )

    events = rental_repo.get_pending_events()

    assert len(events) == 1

    assert events[0]["eventType"] == "rental.confirmed"


def test_duplicate_event(rental_repo):

    rental = create_test_rental(rental_repo)

    event_id = str(uuid4())

    for _ in range(2):

        rental_repo.change_status(
            rental["id"],
            "PENDING_PAYMENT",
            "CONFIRMED",
            "rental.confirmed",
            event_id=event_id
        )

    events = rental_repo.get_pending_events()

    assert len(events) == 1

    assert rental_repo.is_event_processed(event_id)