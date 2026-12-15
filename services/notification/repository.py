import os

from datetime import datetime, timezone
from uuid import uuid4

from services.common.database import Database
from services.common.errors import ProblemError


db = Database(
    os.getenv("DB_PATH", "data/notification.db")
)


MESSAGES = {
    "rental.confirmed": "Аренда подтверждена",
    "rental.cancelled": "Аренда отменена",
    "rental.completed": "Аренда завершена"
}


def initialize_database():
    with db.connect(write=True) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL UNIQUE,
                rental_id TEXT NOT NULL,
                recipient TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN ('SENT', 'FAILED')
                ),
                created_at TEXT NOT NULL
            )
        """)


def serialize_notification(row):
    return {
        "id": row["id"],
        "rentalId": row["rental_id"],
        "recipient": row["recipient"],
        "message": row["message"],
        "status": row["status"]
    }


def create_notification(event):

    event_id = event["eventId"]
    event_type = event["eventType"]
    payload = event["payload"]

    if event_type not in MESSAGES:
        raise ValueError(
            f"Unsupported event: {event_type}"
        )

    with db.connect(write=True) as connection:

        existing = connection.execute("""
            SELECT *
            FROM notifications
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        if existing is not None:
            return serialize_notification(existing)

        notification_id = str(uuid4())

        message = MESSAGES[event_type]

        connection.execute("""
            INSERT INTO notifications (
                id,
                event_id,
                rental_id,
                recipient,
                message,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, 'SENT', ?)
        """, (
            notification_id,
            event_id,
            payload["rentalId"],
            payload["customer"],
            message,
            datetime.now(timezone.utc).isoformat()
        ))

        row = connection.execute("""
            SELECT *
            FROM notifications
            WHERE id = ?
        """, (notification_id,)).fetchone()

        return serialize_notification(row)


def get_notification(notification_id):

    with db.connect() as connection:

        row = connection.execute("""
            SELECT *
            FROM notifications
            WHERE id = ?
        """, (notification_id,)).fetchone()

        if row is None:
            raise ProblemError(
                404,
                "Notification not found",
                "Notification does not exist"
            )

        return serialize_notification(row)


def list_notifications(page, size):

    offset = (page - 1) * size

    with db.connect() as connection:

        total = connection.execute("""
            SELECT COUNT(*)
            FROM notifications
        """).fetchone()[0]

        rows = connection.execute("""
            SELECT *
            FROM notifications
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
        """, (size, offset)).fetchall()

        return {
            "items": [
                serialize_notification(row)
                for row in rows
            ],
            "page": page,
            "size": size,
            "total": total
        }