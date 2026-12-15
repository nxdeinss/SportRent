from uuid import uuid4

import pytest

from services.common.errors import ProblemError
from services.common.idempotency import calculate_hash


def test_same_payload_hash():

    first = {
        "name": "Bike",
        "price": 800
    }

    second = {
        "price": 800,
        "name": "Bike"
    }

    assert calculate_hash(first) == calculate_hash(second)


def test_different_payload_hash():

    assert calculate_hash(
        {"price": 800}
    ) != calculate_hash(
        {"price": 900}
    )


def test_idempotent_request(catalog_repo):

    payload = {
        "name": "Bike",
        "price": 800
    }

    key = str(uuid4())

    first = catalog_repo.create_equipment(
        payload, key
    )

    second = catalog_repo.create_equipment(
        payload, key
    )

    assert first["id"] == second["id"]


def test_idempotency_conflict(catalog_repo):

    key = str(uuid4())

    catalog_repo.create_equipment(
        {
            "name": "Bike",
            "price": 800
        },
        key
    )

    with pytest.raises(ProblemError) as error:

        catalog_repo.create_equipment(
            {
                "name": "Bike",
                "price": 900
            },
            key
        )

    assert error.value.status == 409