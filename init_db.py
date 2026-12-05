# Modified to align the database initialization
# with the original application database schema.

import sqlite3

DB_FILE = 'database.db'


def init_db():
    conn = sqlite3.connect(DB_FILE)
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

    conn.commit()
    conn.close()

    print(f"Database initialized: {DB_FILE}")


if __name__ == "__main__":
    init_db()
