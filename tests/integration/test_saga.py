import os
import time

from uuid import uuid4

import httpx
import pytest


BASE_URL = os.getenv(
    "TEST_BASE_URL",
    "http://localhost:8080"
)

pytestmark = pytest.mark.integration


def headers():

    return {
        "Idempotency-Key": str(uuid4())
    }


def wait_until(check, timeout=30):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        result = check()

        if result:
            return result

        time.sleep(1)

    pytest.fail("Waiting timeout exceeded")


def create_equipment(client):

    response = client.post(
        "/api/v1/equipment",
        headers=headers(),
        json={
            "name": f"Test equipment {uuid4()}",
            "price": 500
        }
    )

    assert response.status_code == 201

    return response.json()["id"]


def create_rental(client, equipment_id, failure=False):

    response = client.post(
        "/api/v1/rentals",
        headers=headers(),
        json={
            "equipmentId": equipment_id,
            "customer": "integration-test",
            "days": 2,
            "simulateFailure": failure
        }
    )

    assert response.status_code == 201

    return response.json()["id"]


def get_rental(client, rental_id):

    response = client.get(
        f"/api/v1/rentals/{rental_id}"
    )

    assert response.status_code == 200

    return response.json()


def wait_for_status(client, rental_id, status):

    def check():

        rental = get_rental(client, rental_id)

        if rental["status"] == status:
            return rental

        return None

    return wait_until(check)


def get_equipment(client, equipment_id):

    page = 1

    while True:

        response = client.get(
            "/api/v1/equipment",
            params={"page": page, "size": 100}
        )

        assert response.status_code == 200

        data = response.json()

        for item in data["items"]:

            if item["id"] == equipment_id:
                return item

        if page * data["size"] >= data["total"]:
            break

        page += 1

    pytest.fail("Equipment not found")


def wait_for_notification(client, rental_id, message):

    def check():

        page = 1

        while True:

            response = client.get(
                "/api/v1/notifications",
                params={"page": page, "size": 100}
            )

            assert response.status_code == 200

            data = response.json()

            for item in data["items"]:

                if (
                    item["rentalId"] == rental_id
                    and item["message"] == message
                    and item["status"] == "SENT"
                ):
                    return item

            if page * data["size"] >= data["total"]:
                return None

            page += 1

    return wait_until(check)


@pytest.fixture
def client():

    with httpx.Client(
        base_url=BASE_URL,
        timeout=30
    ) as client:

        yield client


def test_gateway_health(client):

    response = client.get("/health")

    assert response.status_code == 200

    assert response.json()["status"] == "ok"


def test_internal_api_is_hidden(client):

    response = client.get(
        "/internal/v1/equipment/1"
    )

    assert response.status_code == 404


def test_successful_saga(client):

    equipment_id = create_equipment(client)

    rental_id = create_rental(
        client, equipment_id
    )

    rental = wait_for_status(
        client,
        rental_id,
        "CONFIRMED"
    )

    assert rental["totalAmount"] == 1000

    equipment = get_equipment(
        client, equipment_id
    )

    assert equipment["available"] is False

    wait_for_notification(
        client,
        rental_id,
        "Аренда подтверждена"
    )

    response = client.post(
        f"/api/v1/rentals/{rental_id}/cancel",
        headers=headers()
    )

    assert response.status_code == 200

    assert response.json()["status"] == "CANCELLED"

    equipment = get_equipment(
        client, equipment_id
    )

    assert equipment["available"] is True


def test_failed_saga(client):

    equipment_id = create_equipment(client)

    rental_id = create_rental(
        client,
        equipment_id,
        failure=True
    )

    wait_for_status(
        client,
        rental_id,
        "CANCELLED"
    )

    equipment = get_equipment(
        client, equipment_id
    )

    assert equipment["available"] is True

    wait_for_notification(
        client,
        rental_id,
        "Аренда отменена"
    )


def test_rental_lifecycle(client):

    equipment_id = create_equipment(client)

    rental_id = create_rental(
        client, equipment_id
    )

    wait_for_status(
        client,
        rental_id,
        "CONFIRMED"
    )

    response = client.post(
        f"/api/v1/rentals/{rental_id}/issue",
        headers=headers()
    )

    assert response.status_code == 200

    assert response.json()["status"] == "ACTIVE"

    response = client.post(
        f"/api/v1/rentals/{rental_id}/return",
        headers=headers()
    )

    assert response.status_code == 200

    assert response.json()["status"] == "COMPLETED"

    equipment = get_equipment(
        client, equipment_id
    )

    assert equipment["available"] is True

    wait_for_notification(
        client,
        rental_id,
        "Аренда завершена"
    )


def test_api_idempotency(client):

    equipment_id = create_equipment(client)

    request_headers = headers()

    payload = {
        "equipmentId": equipment_id,
        "customer": "idempotency-test",
        "days": 2,
        "simulateFailure": False
    }

    first = client.post(
        "/api/v1/rentals",
        headers=request_headers,
        json=payload
    )

    second = client.post(
        "/api/v1/rentals",
        headers=request_headers,
        json=payload
    )

    assert first.status_code == 201
    assert second.status_code == 201

    rental_id = first.json()["id"]

    assert rental_id == second.json()["id"]

    wait_for_status(
        client,
        rental_id,
        "CONFIRMED"
    )

    response = client.post(
        f"/api/v1/rentals/{rental_id}/cancel",
        headers=headers()
    )

    assert response.status_code == 200