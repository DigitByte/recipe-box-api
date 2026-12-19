"""Create the users table for the baseline or the users service."""
import os
import sqlite3
from contextlib import closing

from services.common import ROOT

DATABASE = os.getenv("USERS_DB", str(ROOT / "recipes.db"))


def init_db(path=DATABASE):
    with closing(sqlite3.connect(path)) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            )
        """)
        db.commit()


if __name__ == "__main__":
    init_db()
