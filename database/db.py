import sqlite3

conn = sqlite3.connect("tasks.db")
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

cursor.execute("PRAGMA foreign_keys = ON")


def _column_exists(table_name: str, column_name: str) -> bool:
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = cursor.fetchall()
    return any(column["name"] == column_name for column in columns)


def _ensure_column(table_name: str, column_name: str, column_definition: str) -> None:
    if not _column_exists(table_name, column_name):
        cursor.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}"
        )


cursor.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id TEXT,
    subject TEXT,
    topic TEXT,
    task_text TEXT,
    file_path TEXT,
    key_thoughts TEXT,
    full_explanation TEXT,
    solved INTEGER DEFAULT 0,
    solved_at DATETIME,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS task_turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    sender TEXT NOT NULL,
    message_text TEXT NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS user_profiles (
    child_id TEXT PRIMARY KEY,
    grade INTEGER DEFAULT 2,
    preferred_subjects TEXT,
    parent_code TEXT,
    parent_vk_id TEXT
)
""")

_ensure_column("tasks", "solved", "INTEGER DEFAULT 0")
_ensure_column("tasks", "solved_at", "DATETIME")
_ensure_column("user_profiles", "grade", "INTEGER DEFAULT 2")
_ensure_column("user_profiles", "preferred_subjects", "TEXT")
_ensure_column("user_profiles", "parent_code", "TEXT")
_ensure_column("user_profiles", "parent_vk_id", "TEXT")

conn.commit()