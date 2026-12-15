import pytest

from services.common.database import Database

from services.catalog import repository as catalog
from services.payment import repository as payment
from services.rental import repository as rental
from services.notification import repository as notification


@pytest.fixture
def catalog_repo(tmp_path, monkeypatch):

    monkeypatch.setattr(
        catalog,
        "db",
        Database(str(tmp_path / "catalog.db"))
    )

    catalog.initialize_database()

    return catalog


@pytest.fixture
def payment_repo(tmp_path, monkeypatch):

    monkeypatch.setattr(
        payment,
        "db",
        Database(str(tmp_path / "payment.db"))
    )

    payment.initialize_database()

    return payment


@pytest.fixture
def rental_repo(tmp_path, monkeypatch):

    monkeypatch.setattr(
        rental,
        "db",
        Database(str(tmp_path / "rental.db"))
    )

    rental.initialize_database()

    return rental


@pytest.fixture
def notification_repo(tmp_path, monkeypatch):

    monkeypatch.setattr(
        notification,
        "db",
        Database(str(tmp_path / "notification.db"))
    )

    notification.initialize_database()

    return notification