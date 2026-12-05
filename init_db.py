# Modified to align the database initialization
# with the original application database schema.

import sqlite3
from pathlib import Path
from contextlib import closing

DB_FILE = str(Path(__file__).resolve().parent / 'database.db')


def init_db():
    with closing(sqlite3.connect(DB_FILE)) as conn, conn:
        cursor = conn.cursor()

        # Main table for videos
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            filename TEXT,
            poster TEXT,
            description TEXT,
            transcrib TEXT,
            notes TEXT,
            cheatsheet TEXT,
            interview_qas TEXT,
            mcqs TEXT,
            bertscore REAL,
            tags TEXT,
            status TEXT DEFAULT 'queued'
        )
        """)


    print(f"Database initialized: {DB_FILE}")


if __name__ == "__main__":
    init_db()
