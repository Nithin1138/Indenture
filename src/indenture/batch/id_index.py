"""Bounded-memory disk-backed uniqueness index for streaming batch item IDs."""

from __future__ import annotations

import sqlite3
import tempfile
import weakref
from collections.abc import Iterator, MutableSet
from contextlib import suppress
from types import TracebackType


class DiskBackedItemIdIndex(MutableSet[str]):
    """MutableSet maintaining exact item_id uniqueness in O(chunk_size) heap RAM.

    Buffers up to ``flush_threshold`` IDs in a bounded staging set and flushes
    batches into an indexed temporary SQLite WITHOUT ROWID table with a 1 MiB
    page cache cap (``cache_size = -1024``).
    """

    def __init__(self, *, flush_threshold: int = 1000) -> None:
        if flush_threshold < 1:
            raise ValueError("flush_threshold must be >= 1.")
        self._flush_threshold = flush_threshold
        self._pending: set[str] = set()
        self._total_count = 0
        self._closed = False
        self._tmp_dir = tempfile.TemporaryDirectory(prefix="indenture_ids_")
        self._db_path = f"{self._tmp_dir.name}/seen_ids.sqlite3"
        self._conn = sqlite3.connect(self._db_path, isolation_level=None)
        self._conn.execute("PRAGMA journal_mode = OFF")
        self._conn.execute("PRAGMA synchronous = OFF")
        self._conn.execute("PRAGMA temp_store = FILE")
        self._conn.execute("PRAGMA cache_size = -1024")
        self._conn.execute("CREATE TABLE seen (item_id TEXT PRIMARY KEY) WITHOUT ROWID")
        self._finalizer = weakref.finalize(self, self._cleanup_resources, self._conn, self._tmp_dir)

    @staticmethod
    def _cleanup_resources(
        conn: sqlite3.Connection, tmp_dir: tempfile.TemporaryDirectory[str]
    ) -> None:
        with suppress(sqlite3.Error):
            conn.close()
        with suppress(OSError):
            tmp_dir.cleanup()

    def close(self) -> None:
        """Close the SQLite handle and delete temporary index files."""
        if not self._closed:
            self._closed = True
            self._pending.clear()
            self._finalizer()

    def __enter__(self) -> DiskBackedItemIdIndex:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        del exc_type, exc_val, exc_tb
        self.close()

    def _flush(self) -> None:
        if not self._pending:
            return
        self._conn.execute("BEGIN")
        try:
            self._conn.executemany(
                "INSERT OR IGNORE INTO seen (item_id) VALUES (?)",
                ((item_id,) for item_id in self._pending),
            )
            self._conn.execute("COMMIT")
        except Exception:
            with suppress(sqlite3.Error):
                self._conn.execute("ROLLBACK")
            raise
        self._pending.clear()

    def __contains__(self, value: object) -> bool:
        if not isinstance(value, str):
            return False
        if self._closed:
            return False
        if value in self._pending:
            return True
        cur = self._conn.execute("SELECT 1 FROM seen WHERE item_id = ? LIMIT 1", (value,))
        return cur.fetchone() is not None

    def __iter__(self) -> Iterator[str]:
        if self._closed:
            return iter(())
        self._flush()
        cur = self._conn.execute("SELECT item_id FROM seen ORDER BY item_id")
        return (str(row[0]) for row in cur)

    def __len__(self) -> int:
        return self._total_count

    @property
    def pending_buffer_size(self) -> int:
        """Current count of un-flushed IDs held in RAM."""
        return len(self._pending)

    def add(self, value: str) -> None:
        """Insert ``value`` if not already present, flushing when chunk threshold is reached."""
        if self._closed:
            raise RuntimeError("Cannot add to a closed DiskBackedItemIdIndex.")
        if value in self:
            return
        self._pending.add(value)
        self._total_count += 1
        if len(self._pending) >= self._flush_threshold:
            self._flush()

    def discard(self, value: str) -> None:
        """Remove ``value`` if present in staging buffer or SQLite index."""
        if self._closed:
            return
        if value in self._pending:
            self._pending.remove(value)
            self._total_count = max(0, self._total_count - 1)
            return
        cur = self._conn.execute("DELETE FROM seen WHERE item_id = ?", (value,))
        if cur.rowcount > 0:
            self._total_count = max(0, self._total_count - 1)
