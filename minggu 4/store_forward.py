"""Offline Store-and-Forward berbasis SQLite (jawaban C6).

Payload Protobuf disimpan ke tabel pending_telemetry saat broker pusat terputus,
lalu dikirim ulang secara FIFO dan dihapus hanya setelah publish sukses.
"""
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Callable

SCHEMA = """
CREATE TABLE IF NOT EXISTS pending_telemetry (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    payload_proto BLOB    NOT NULL,
    created_at    TEXT    NOT NULL
);
"""


class StoreForward:
    def __init__(self, db_path: str = "store_forward.db", max_rows: int = 100_000):
        self.max_rows = max_rows
        self._lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(SCHEMA)
        self._db.commit()

    def enqueue(self, payload: bytes) -> int:
        """Simpan satu payload. Jika melebihi max_rows, buang yang tertua (ring buffer)."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO pending_telemetry (payload_proto, created_at) VALUES (?, ?)",
                (payload, now))
            self._db.execute(
                "DELETE FROM pending_telemetry WHERE id <= "
                "(SELECT MAX(id) FROM pending_telemetry) - ?", (self.max_rows,))
            self._db.commit()
            return cur.lastrowid

    def pending_count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM pending_telemetry").fetchone()[0]

    def flush(self, publish: Callable[[bytes], bool], batch_size: int = 100) -> int:
        """Kirim antrean FIFO. `publish(payload)` mengembalikan True bila sukses.
        Berhenti pada kegagalan pertama agar urutan tetap terjaga. Return jumlah terkirim."""
        sent = 0
        while True:
            with self._lock:
                rows = self._db.execute(
                    "SELECT id, payload_proto FROM pending_telemetry ORDER BY id ASC LIMIT ?",
                    (batch_size,)).fetchall()
            if not rows:
                return sent
            for row_id, payload in rows:
                ok = False
                try:
                    ok = publish(bytes(payload))
                except Exception:
                    ok = False
                if not ok:
                    return sent
                with self._lock:  # hapus HANYA setelah sukses terkirim
                    self._db.execute("DELETE FROM pending_telemetry WHERE id = ?", (row_id,))
                    self._db.commit()
                sent += 1

    def close(self):
        self._db.close()
