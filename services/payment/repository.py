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
    os.getenv("DB_PATH", "data/payment.db")
)


def initialize_database():
    with db.connect(write=True) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                rental_id TEXT NOT NULL UNIQUE,
                amount INTEGER NOT NULL CHECK (amount > 0),
                currency TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN (
                        'PENDING',
                        'COMPLETED',
                        'FAILED',
                        'REFUNDED'
                    )
                )
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS refunds (
                id TEXT PRIMARY KEY,
                payment_id TEXT NOT NULL UNIQUE,
                amount INTEGER NOT NULL CHECK (amount > 0),
                FOREIGN KEY (payment_id)
                    REFERENCES payments(id)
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


def serialize_payment(row):
    return {
        "id": row["id"],
        "rentalId": row["rental_id"],
        "amount": row["amount"],
        "currency": row["currency"],
        "status": row["status"]
    }


def create_event(event_type, payment):
    return {
        "eventId": str(uuid4()),
        "eventType": event_type,
        "schemaVersion": 1,
        "occurredAt": datetime.now(
            timezone.utc
        ).isoformat(),
        "correlationId": payment["rentalId"],
        "payload": {
            "paymentId": payment["id"],
            "rentalId": payment["rentalId"],
            "amount": payment["amount"],
            "currency": payment["currency"]
        }
    }


def save_event(connection, event):
    connection.execute("""
        INSERT INTO outbox (
            event_id,
            event_type,
            body
        )
        VALUES (?, ?, ?)
    """, (
        event["eventId"],
        event["eventType"],
        json.dumps(event, ensure_ascii=False)
    ))


def create_payment(payload: dict, key: str):
    operation = "create_payment"

    with db.connect(write=True) as connection:

        saved = get_saved_response(
            connection, operation, key, payload
        )

        if saved is not None:
            return saved["response"]

        existing = connection.execute("""
            SELECT id FROM payments
            WHERE rental_id = ?
        """, (payload["rentalId"],)).fetchone()

        if existing is not None:
            raise ProblemError(
                409,
                "Payment already exists",
                "Rental already has a payment"
            )

        payment_id = str(uuid4())

        connection.execute("""
            INSERT INTO payments (
                id,
                rental_id,
                amount,
                currency,
                status
            )
            VALUES (?, ?, ?, ?, 'PENDING')
        """, (
            payment_id,
            payload["rentalId"],
            payload["amount"],
            payload["currency"]
        ))

        failed = payload["simulateFailure"]

        status = "FAILED" if failed else "COMPLETED"

        event_type = (
            "payment.failed"
            if failed
            else "payment.completed"
        )

        connection.execute("""
            UPDATE payments
            SET status = ?
            WHERE id = ?
        """, (status, payment_id))

        payment = {
            "id": payment_id,
            "rentalId": payload["rentalId"],
            "amount": payload["amount"],
            "currency": payload["currency"],
            "status": status
        }

        event = create_event(event_type, payment)

        save_event(connection, event)

        result = {
            **payment,
            "status": "PENDING"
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


def get_payment(payment_id: str):
    with db.connect() as connection:

        row = connection.execute("""
            SELECT *
            FROM payments
            WHERE id = ?
        """, (payment_id,)).fetchone()

        if row is None:
            raise ProblemError(
                404,
                "Payment not found",
                "Payment does not exist"
            )

        return serialize_payment(row)


def create_refund(payload: dict, key: str):
    operation = "create_refund"

    with db.connect(write=True) as connection:

        saved = get_saved_response(
            connection, operation, key, payload
        )

        if saved is not None:
            return saved["response"]

        payment = connection.execute("""
            SELECT *
            FROM payments
            WHERE id = ?
        """, (payload["paymentId"],)).fetchone()

        if payment is None:
            raise ProblemError(
                404,
                "Payment not found",
                "Payment does not exist"
            )

        if payment["status"] != "COMPLETED":
            raise ProblemError(
                409,
                "Refund unavailable",
                "Only completed payments can be refunded"
            )

        if payment["amount"] != payload["amount"]:
            raise ProblemError(
                409,
                "Invalid refund amount",
                "Only full refunds are supported"
            )

        refund_id = str(uuid4())

        connection.execute("""
            INSERT INTO refunds (
                id,
                payment_id,
                amount
            )
            VALUES (?, ?, ?)
        """, (
            refund_id,
            payload["paymentId"],
            payload["amount"]
        ))

        connection.execute("""
            UPDATE payments
            SET status = 'REFUNDED'
            WHERE id = ?
        """, (payload["paymentId"],))

        result = {
            "id": refund_id,
            "paymentId": payload["paymentId"],
            "amount": payload["amount"]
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


def mark_event_published(event_id: str):
    with db.connect(write=True) as connection:

        connection.execute("""
            UPDATE outbox
            SET published = 1
            WHERE event_id = ?
        """, (event_id,))