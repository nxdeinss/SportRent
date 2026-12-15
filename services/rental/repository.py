import os
import json

from datetime import datetime, timezone
from uuid import uuid4

from services.common.database import Database
from services.common.errors import ProblemError
from services.common.idempotency import (
    initialize_idempotency,
    get_saved_response,
    save_response
)


db = Database(
    os.getenv("DB_PATH", "data/rental.db")
)


def initialize_database():
    with db.connect(write=True) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS rentals (
                id TEXT PRIMARY KEY,
                equipment_id INTEGER NOT NULL,
                customer TEXT NOT NULL,
                days INTEGER NOT NULL,
                total_amount INTEGER NOT NULL,
                status TEXT NOT NULL,
                reservation_id TEXT,
                payment_id TEXT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS processed_events (
                event_id TEXT PRIMARY KEY
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS outbox (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                body TEXT NOT NULL,
                published INTEGER NOT NULL DEFAULT 0
            )
        """)

        initialize_idempotency(connection)


def serialize_rental(row):
    return {
        "id": row["id"],
        "equipmentId": row["equipment_id"],
        "customer": row["customer"],
        "days": row["days"],
        "totalAmount": row["total_amount"],
        "currency": "RUB",
        "status": row["status"],
        "reservationId": row["reservation_id"],
        "paymentId": row["payment_id"]
    }


def get_rental(rental_id):
    with db.connect() as connection:

        row = connection.execute("""
            SELECT * FROM rentals
            WHERE id = ?
        """, (rental_id,)).fetchone()

        if row is None:
            raise ProblemError(
                404,
                "Rental not found",
                "Rental does not exist"
            )

        return serialize_rental(row)


def list_rentals(page, size):
    offset = (page - 1) * size

    with db.connect() as connection:

        total = connection.execute("""
            SELECT COUNT(*) FROM rentals
        """).fetchone()[0]

        rows = connection.execute("""
            SELECT * FROM rentals
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
        """, (size, offset)).fetchall()

        return {
            "items": [
                serialize_rental(row)
                for row in rows
            ],
            "page": page,
            "size": size,
            "total": total
        }


def find_saved(operation, key, payload):
    with db.connect() as connection:
        saved = get_saved_response(
            connection, operation, key, payload
        )

        if saved is not None:
            return saved["response"]

        return None


def create_rental(rental_id, payload, amount, key):
    with db.connect(write=True) as connection:

        saved = get_saved_response(
            connection,
            "create_rental",
            key,
            payload
        )

        if saved is not None:
            return saved["response"]

        connection.execute("""
            INSERT INTO rentals (
                id,
                equipment_id,
                customer,
                days,
                total_amount,
                status
            )
            VALUES (?, ?, ?, ?, ?, 'PENDING_PAYMENT')
        """, (
            rental_id,
            payload["equipmentId"],
            payload["customer"],
            payload["days"],
            amount
        ))

        row = connection.execute("""
            SELECT * FROM rentals WHERE id = ?
        """, (rental_id,)).fetchone()

        result = serialize_rental(row)

        save_response(
            connection,
            "create_rental",
            key,
            payload,
            result,
            201
        )

        return result


def set_reservation(rental_id, reservation_id):
    with db.connect(write=True) as connection:
        connection.execute("""
            UPDATE rentals
            SET reservation_id = ?
            WHERE id = ?
        """, (reservation_id, rental_id))


def set_payment(rental_id, payment_id):
    with db.connect(write=True) as connection:
        connection.execute("""
            UPDATE rentals
            SET payment_id = ?
            WHERE id = ?
        """, (payment_id, rental_id))


def save_event(connection, event_type, rental):
    event = {
        "eventId": str(uuid4()),
        "eventType": event_type,
        "schemaVersion": 1,
        "occurredAt": datetime.now(
            timezone.utc
        ).isoformat(),
        "correlationId": rental["id"],
        "payload": {
            "rentalId": rental["id"],
            "customer": rental["customer"],
            "equipmentId": rental["equipmentId"],
            "status": rental["status"]
        }
    }

    connection.execute("""
        INSERT INTO outbox (
            event_id,
            event_type,
            body
        )
        VALUES (?, ?, ?)
    """, (
        event["eventId"],
        event_type,
        json.dumps(event, ensure_ascii=False)
    ))


def change_status(
    rental_id,
    expected_status,
    new_status,
    event_type=None,
    event_id=None,
    operation=None,
    key=None,
    payload=None
):
    with db.connect(write=True) as connection:

        if operation is not None:
            saved = get_saved_response(
                connection,
                operation,
                key,
                payload
            )

            if saved is not None:
                return saved["response"]

        if event_id is not None:
            processed = connection.execute("""
                SELECT event_id
                FROM processed_events
                WHERE event_id = ?
            """, (event_id,)).fetchone()

            if processed is not None:
                row = connection.execute("""
                    SELECT * FROM rentals
                    WHERE id = ?
                """, (rental_id,)).fetchone()

                return serialize_rental(row)

        cursor = connection.execute("""
            UPDATE rentals
            SET status = ?
            WHERE id = ? AND status = ?
        """, (
            new_status,
            rental_id,
            expected_status
        ))

        if cursor.rowcount == 0:
            raise ProblemError(
                409,
                "Invalid rental status",
                "Operation is not allowed"
            )

        row = connection.execute("""
            SELECT * FROM rentals
            WHERE id = ?
        """, (rental_id,)).fetchone()

        rental = serialize_rental(row)

        if event_type is not None:
            save_event(
                connection,
                event_type,
                rental
            )

        if event_id is not None:
            connection.execute("""
                INSERT INTO processed_events (event_id)
                VALUES (?)
            """, (event_id,))

        if operation is not None:
            save_response(
                connection,
                operation,
                key,
                payload,
                rental,
                200
            )

        return rental


def is_event_processed(event_id):
    with db.connect() as connection:
        row = connection.execute("""
            SELECT event_id
            FROM processed_events
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        return row is not None


def get_pending_events():
    with db.connect() as connection:

        rows = connection.execute("""
            SELECT event_id, event_type, body
            FROM outbox
            WHERE published = 0
            ORDER BY rowid
            LIMIT 100
        """).fetchall()

        return [
            {
                "eventId": row["event_id"],
                "eventType": row["event_type"],
                "body": json.loads(row["body"])
            }
            for row in rows
        ]


def mark_event_published(event_id):
    with db.connect(write=True) as connection:
        connection.execute("""
            UPDATE outbox
            SET published = 1
            WHERE event_id = ?
        """, (event_id,))