import fcntl
import os
import sqlite3
import threading
from contextlib import contextmanager

DB_PATH = os.environ.get("DB_PATH", "/data/logbook.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama_asisten TEXT NOT NULL,
    nim_asisten TEXT NOT NULL,
    modul TEXT NOT NULL,
    tanggal TEXT NOT NULL,
    status_hadir TEXT NOT NULL,
    container_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (nim_asisten, modul, tanggal)
);

CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attendance_id INTEGER NOT NULL UNIQUE
        REFERENCES attendance (id) ON DELETE CASCADE,
    materi TEXT NOT NULL DEFAULT '',
    kendala TEXT NOT NULL DEFAULT '',
    catatan_koreksi TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_logs_status ON logs (status);
"""

_local = threading.local()


def connect():
    """Satu koneksi per thread, dipakai ulang antar request."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")
        _local.conn = conn
    return conn


@contextmanager
def write():
    # BEGIN IMMEDIATE langsung mengambil kunci tulis, jadi data yang dibaca
    # di dalam transaksi tidak bisa diubah replika lain sebelum commit.
    conn = connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def init():
    # Beberapa replika bisa start bersamaan, jadi pembuatan tabel
    # dijaga file lock yang ada di volume yang sama.
    folder = os.path.dirname(os.path.abspath(DB_PATH))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, ".init.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        conn = connect()
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
