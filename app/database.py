import os

import psycopg2
from psycopg2.extras import RealDictCursor


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        database=os.getenv("DB_NAME", "sportrent"),
        user=os.getenv("DB_USER", "sportrent"),
        password=os.getenv("DB_PASSWORD", "sportrent"),
        connect_timeout=5
    )


def get_equipment():
    connection = get_connection()

    try:
        with connection.cursor(
            cursor_factory=RealDictCursor
        ) as cursor:

            cursor.execute("""
                SELECT id, name, price, available
                FROM equipment
                ORDER BY id
            """)

            return cursor.fetchall()

    finally:
        connection.close()