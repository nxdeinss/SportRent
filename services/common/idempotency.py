import hashlib
import json

from services.common.errors import ProblemError


def initialize_idempotency(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS idempotency (
            operation TEXT NOT NULL,
            key TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            response TEXT NOT NULL,
            status_code INTEGER NOT NULL,
            PRIMARY KEY (operation, key)
        )
    """)


def calculate_hash(payload):
    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def get_saved_response(
    connection,
    operation,
    key,
    payload
):
    row = connection.execute("""
        SELECT request_hash, response, status_code
        FROM idempotency
        WHERE operation = ? AND key = ?
    """, (operation, key)).fetchone()

    if row is None:
        return None

    if row["request_hash"] != calculate_hash(payload):
        raise ProblemError(
            409,
            "Idempotency conflict",
            "The same key was used with different data"
        )

    return {
        "response": json.loads(row["response"]),
        "status_code": row["status_code"]
    }


def save_response(
    connection,
    operation,
    key,
    payload,
    response,
    status_code
):
    connection.execute("""
        INSERT INTO idempotency (
            operation,
            key,
            request_hash,
            response,
            status_code
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        operation,
        key,
        calculate_hash(payload),
        json.dumps(response, ensure_ascii=False),
        status_code
    ))