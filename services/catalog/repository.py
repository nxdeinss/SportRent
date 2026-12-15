
import os

from uuid import uuid4

from services.common.database import Database
from services.common.errors import ProblemError
from services.common.idempotency import (
    initialize_idempotency,
    get_saved_response,
    save_response
)


db = Database(
    os.getenv("DB_PATH", "data/catalog.db")
)


def initialize_database():
    with db.connect(write=True) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS equipment (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price INTEGER NOT NULL CHECK (price > 0),
                available INTEGER NOT NULL DEFAULT 1
                    CHECK (available IN (0, 1))
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS reservations (
                id TEXT PRIMARY KEY,
                equipment_id INTEGER NOT NULL,
                rental_id TEXT NOT NULL UNIQUE,
                released INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (equipment_id)
                    REFERENCES equipment(id)
            )
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
                unique_active_reservation
            ON reservations(equipment_id)
            WHERE released = 0
        """)

        initialize_idempotency(connection)

        count = connection.execute(
            "SELECT COUNT(*) FROM equipment"
        ).fetchone()[0]

        if count == 0:
            connection.executemany("""
                INSERT INTO equipment (name, price)
                VALUES (?, ?)
            """, [
                ("Горный велосипед", 800),
                ("Сноуборд", 1200),
                ("Коньки", 400),
                ("Теннисная ракетка", 300),
                ("Самокат", 600),
                ("Горные лыжи", 1000)
            ])


def serialize_equipment(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "price": row["price"],
        "available": bool(row["available"])
    }


def list_equipment(page: int, size: int):
    offset = (page - 1) * size

    with db.connect() as connection:

        total = connection.execute("""
            SELECT COUNT(*) FROM equipment
        """).fetchone()[0]

        rows = connection.execute("""
            SELECT *
            FROM equipment
            ORDER BY id
            LIMIT ? OFFSET ?
        """, (size, offset)).fetchall()

        return {
            "items": [
                serialize_equipment(row)
                for row in rows
            ],
            "page": page,
            "size": size,
            "total": total
        }


def get_equipment(equipment_id: int):
    with db.connect() as connection:

        row = connection.execute("""
            SELECT *
            FROM equipment
            WHERE id = ?
        """, (equipment_id,)).fetchone()

        if row is None:
            raise ProblemError(
                404,
                "Equipment not found",
                "Equipment does not exist"
            )

        return serialize_equipment(row)


def create_equipment(payload: dict, key: str):
    operation = "create_equipment"

    with db.connect(write=True) as connection:

        saved = get_saved_response(
            connection, operation, key, payload
        )

        if saved is not None:
            return saved["response"]

        cursor = connection.execute("""
            INSERT INTO equipment (name, price)
            VALUES (?, ?)
        """, (
            payload["name"],
            payload["price"]
        ))

        result = {
            "id": cursor.lastrowid,
            "name": payload["name"],
            "price": payload["price"],
            "available": True
        }

        save_response(
            connection,
            operation,
            key,
            payload,
            result,
            201
        )

        return result


def create_reservation(payload: dict, key: str):
    operation = "create_reservation"

    with db.connect(write=True) as connection:

        saved = get_saved_response(
            connection, operation, key, payload
        )

        if saved is not None:
            return saved["response"]

        equipment_id = payload["equipmentId"]
        rental_id = payload["rentalId"]

        existing = connection.execute("""
            SELECT id FROM reservations
            WHERE rental_id = ?
        """, (rental_id,)).fetchone()

        if existing is not None:
            raise ProblemError(
                409,
                "Reservation already exists",
                "Rental already has a reservation"
            )

        equipment = connection.execute("""
            SELECT *
            FROM equipment
            WHERE id = ?
        """, (equipment_id,)).fetchone()

        if equipment is None:
            raise ProblemError(
                404,
                "Equipment not found",
                "Equipment does not exist"
            )

        if not equipment["available"]:
            raise ProblemError(
                409,
                "Equipment unavailable",
                "Equipment is already reserved"
            )

        reservation_id = str(uuid4())

        connection.execute("""
            INSERT INTO reservations (
                id, equipment_id, rental_id
            )
            VALUES (?, ?, ?)
        """, (
            reservation_id,
            equipment_id,
            rental_id
        ))

        connection.execute("""
            UPDATE equipment
            SET available = 0
            WHERE id = ?
        """, (equipment_id,))

        result = {
            "id": reservation_id,
            "equipmentId": equipment_id,
            "rentalId": rental_id
        }

        save_response(
            connection,
            operation,
            key,
            payload,
            result,
            201
        )

        return result


def release_reservation(reservation_id: str, key: str):
    operation = "release_reservation"

    payload = {
        "reservationId": reservation_id
    }

    with db.connect(write=True) as connection:

        saved = get_saved_response(
            connection, operation, key, payload
        )

        if saved is not None:
            return

        reservation = connection.execute("""
            SELECT *
            FROM reservations
            WHERE id = ?
        """, (reservation_id,)).fetchone()

        if reservation is None:
            raise ProblemError(
                404,
                "Reservation not found",
                "Reservation does not exist"
            )

        if not reservation["released"]:

            connection.execute("""
                UPDATE reservations
                SET released = 1
                WHERE id = ?
            """, (reservation_id,))

            connection.execute("""
                UPDATE equipment
                SET available = 1
                WHERE id = ?
            """, (reservation["equipment_id"],))

        save_response(
            connection,
            operation,
            key,
            payload,
            None,
            204
        )
