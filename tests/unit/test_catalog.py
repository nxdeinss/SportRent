from uuid import uuid4

import pytest

from services.common.errors import ProblemError


def test_initial_equipment(catalog_repo):

    result = catalog_repo.list_equipment(1, 20)

    assert result["total"] == 6


def test_get_equipment(catalog_repo):

    equipment = catalog_repo.get_equipment(1)

    assert equipment["id"] == 1
    assert equipment["price"] == 800
    assert equipment["available"] is True


def test_create_equipment(catalog_repo):

    result = catalog_repo.create_equipment(
        {
            "name": "Баскетбольный мяч",
            "price": 250
        },
        str(uuid4())
    )

    assert result["name"] == "Баскетбольный мяч"
    assert result["price"] == 250
    assert result["available"] is True


def test_reserve_equipment(catalog_repo):

    reservation = catalog_repo.create_reservation(
        {
            "equipmentId": 1,
            "rentalId": str(uuid4())
        },
        str(uuid4())
    )

    assert reservation["equipmentId"] == 1

    equipment = catalog_repo.get_equipment(1)

    assert equipment["available"] is False


def test_double_reservation(catalog_repo):

    catalog_repo.create_reservation(
        {
            "equipmentId": 1,
            "rentalId": str(uuid4())
        },
        str(uuid4())
    )

    with pytest.raises(ProblemError) as error:

        catalog_repo.create_reservation(
            {
                "equipmentId": 1,
                "rentalId": str(uuid4())
            },
            str(uuid4())
        )

    assert error.value.status == 409


def test_release_equipment(catalog_repo):

    reservation = catalog_repo.create_reservation(
        {
            "equipmentId": 1,
            "rentalId": str(uuid4())
        },
        str(uuid4())
    )

    catalog_repo.release_reservation(
        reservation["id"],
        str(uuid4())
    )

    equipment = catalog_repo.get_equipment(1)

    assert equipment["available"] is True


def test_equipment_not_found(catalog_repo):

    with pytest.raises(ProblemError) as error:

        catalog_repo.get_equipment(99999)

    assert error.value.status == 404