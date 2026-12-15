import sqlite3

from contextlib import contextmanager
from pathlib import Path


class Database:

    def __init__(self, path: str):
        self.path = path

        Path(path).parent.mkdir(
            parents=True,
            exist_ok=True
        )

    @contextmanager
    def connect(self, write: bool = False):
        connection = sqlite3.connect(
            self.path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")

        try:
            if write:
                connection.execute("BEGIN IMMEDIATE")

            yield connection

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()