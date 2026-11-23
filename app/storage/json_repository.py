import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

from app.core.exceptions import StorageError

logger = logging.getLogger(__name__)

Record = dict[str, Any]


class JsonRepository:
    """Thread-safe list-of-records store backed by a single JSON file.

    Compound operations (check-then-write) should be wrapped in ``with repo.lock``;
    the lock is re-entrant so the repository methods can be used inside it.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.lock = threading.RLock()
        self._ensure_file()

    def _ensure_file(self) -> None:
        with self.lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                if not self.path.exists():
                    self._write([])
            except OSError as exc:
                logger.error("Cannot initialise storage file %s: %s", self.path, exc)
                raise StorageError() from exc

    def read_all(self) -> list[Record]:
        with self.lock:
            try:
                if not self.path.exists():
                    return []
                content = self.path.read_text(encoding="utf-8")
            except OSError as exc:
                logger.error("Cannot read %s: %s", self.path, exc)
                raise StorageError() from exc
            if not content.strip():
                return []
            try:
                data = json.loads(content)
            except json.JSONDecodeError as exc:
                # Never overwrite a malformed file: it may be recoverable by hand.
                logger.error("Malformed JSON in %s: %s", self.path, exc)
                raise StorageError() from exc
            if not isinstance(data, list):
                logger.error("Unexpected JSON structure in %s", self.path)
                raise StorageError()
            return data

    def write_all(self, records: list[Record]) -> None:
        with self.lock:
            self._write(records)

    def _write(self, records: list[Record]) -> None:
        tmp_name: str | None = None
        try:
            fd, tmp_name = tempfile.mkstemp(
                dir=self.path.parent, prefix=self.path.name, suffix=".tmp"
            )
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                json.dump(records, tmp, indent=2, ensure_ascii=False)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_name, self.path)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Cannot write %s: %s", self.path, exc)
            if tmp_name and os.path.exists(tmp_name):
                try:
                    os.remove(tmp_name)
                except OSError:
                    pass
            raise StorageError() from exc

    def find(self, predicate: Callable[[Record], bool]) -> list[Record]:
        return [r for r in self.read_all() if predicate(r)]

    def find_one(self, predicate: Callable[[Record], bool]) -> Record | None:
        return next((r for r in self.read_all() if predicate(r)), None)

    def insert(self, record: Record) -> Record:
        with self.lock:
            records = self.read_all()
            records.append(record)
            self._write(records)
            return record

    def update(self, predicate: Callable[[Record], bool], changes: Record) -> Record | None:
        """Merge ``changes`` into the first matching record; return it or None."""
        with self.lock:
            records = self.read_all()
            for record in records:
                if predicate(record):
                    record.update(changes)
                    self._write(records)
                    return record
            return None

    def delete(self, predicate: Callable[[Record], bool]) -> int:
        """Delete all matching records; return how many were removed."""
        with self.lock:
            records = self.read_all()
            kept = [r for r in records if not predicate(r)]
            removed = len(records) - len(kept)
            if removed:
                self._write(kept)
            return removed
