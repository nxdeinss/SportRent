from uuid import uuid4

import pytest

from services.common.errors import ProblemError


def payment_payload(simulate_failure=False):

    return {
        "rentalId": str(uuid4()),
        "amount": 1600,
        "currency": "RUB",
        "simulateFailure": simulate_failure
    }


def test_successful_payment(payment_repo):

    payment = payment_repo.create_payment(
        payment_payload(),
        str(uuid4())
    )

    assert payment["status"] == "PENDING"

    actual = payment_repo.get_payment(
        payment["id"]
    )

    assert actual["status"] == "COMPLETED"


def test_failed_payment(payment_repo):

    payment = payment_repo.create_payment(
        payment_payload(True),
        str(uuid4())
    )

    actual = payment_repo.get_payment(
        payment["id"]
    )

    assert actual["status"] == "FAILED"


def test_payment_idempotency(payment_repo):

    payload = payment_payload()

    key = str(uuid4())

    first = payment_repo.create_payment(
        payload, key
    )

    second = payment_repo.create_payment(
        payload, key
    )

    assert first["id"] == second["id"]


def test_refund(payment_repo):

    payment = payment_repo.create_payment(
        payment_payload(),
        str(uuid4())
    )

    refund = payment_repo.create_refund(
        {
            "paymentId": payment["id"],
            "amount": 1600
        },
        str(uuid4())
    )

    assert refund["amount"] == 1600

    actual = payment_repo.get_payment(
        payment["id"]
    )

    assert actual["status"] == "REFUNDED"


def test_refund_failed_payment(payment_repo):

    payment = payment_repo.create_payment(
        payment_payload(True),
        str(uuid4())
    )

    with pytest.raises(ProblemError) as error:

        payment_repo.create_refund(
            {
                "paymentId": payment["id"],
                "amount": 1600
            },
            str(uuid4())
        )

    assert error.value.status == 409


def test_payment_outbox(payment_repo):

    payment_repo.create_payment(
        payment_payload(),
        str(uuid4())
    )

    events = payment_repo.get_pending_events()

    assert len(events) == 1

    assert events[0]["eventType"] == "payment.completed"


def test_mark_event_published(payment_repo):

    payment_repo.create_payment(
        payment_payload(),
        str(uuid4())
    )

    event = payment_repo.get_pending_events()[0]

    payment_repo.mark_event_published(
        event["eventId"]
    )

    assert payment_repo.get_pending_events() == []