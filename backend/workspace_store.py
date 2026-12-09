"""Crash-consistent UTF-8 CSV repositories shared by the AI workspace.

A transaction writes a complete immutable generation, then atomically switches a
manifest. Readers see either the old or the new related tables. Historical
generations are retained so an in-flight reader never loses its snapshot.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from threading import RLock
import csv
import json
import os
import re
import shutil
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent.parent
_LOCKS = {}
_LOCKS_GUARD = RLock()
_TABLE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def _table_name(table):
    value = str(table).removesuffix(".csv")
    if not _TABLE.fullmatch(value):
        raise ValueError("Invalid CSV repository name")
    return value


class _Transaction:
    def __init__(self, store):
        self.store = store
        self.tables = {}
        self.headers = {}
        self.source = store._snapshot()

    def rows(self, table):
        name = _table_name(table)
        if name not in self.tables:
            self.tables[name], self.headers[name] = self.store._read_file(self.source / (name + ".csv"))
        return self.tables[name]

    def replace(self, table, rows):
        name = _table_name(table)
        self.rows(name)
        self.tables[name] = [dict(row) for row in rows]

    def commit(self):
        if not self.tables:
            return
        destination = self.store.directory / ".generations" / uuid.uuid4().hex
        destination.mkdir(parents=True)
        try:
            # Snapshot every existing CSV so related tables share one manifest.
            for old in self.source.glob("*.csv"):
                if old.stem not in self.tables:
                    shutil.copyfile(old, destination / old.name)
            for name, rows in self.tables.items():
                fields = list(self.headers.get(name, []))
                for row in rows:
                    for key in row:
                        if key not in fields:
                            fields.append(key)
                if not fields:
                    fields = ["_empty"]
                with (destination / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
                    writer.writeheader()
                    writer.writerows(rows)
                    stream.flush()
                    os.fsync(stream.fileno())
            manifest = {"version": 1, "generation": destination.name}
            handle, temporary = tempfile.mkstemp(prefix=".manifest-", dir=self.store.directory)
            try:
                with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
                    json.dump(manifest, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.store.directory / "manifest.json")
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        except Exception:
            # An incomplete generation is never referenced by the manifest.
            raise


class CsvStore:
    def __init__(self, directory=None):
        candidate = Path(directory or os.getenv("WORKSPACE_DATA_DIR") or ROOT / "data" / "workspace").expanduser()
        if directory is None and not candidate.is_absolute():
            candidate = ROOT / candidate
        self.directory = candidate.resolve()
        with _LOCKS_GUARD:
            self.lock = _LOCKS.setdefault(str(self.directory), RLock())

    def _snapshot(self):
        manifest = self.directory / "manifest.json"
        if not manifest.exists():
            return self.directory
        data = json.loads(manifest.read_text(encoding="utf-8"))
        generation = data.get("generation", "")
        if not re.fullmatch(r"[a-f0-9]{32}", generation):
            raise ValueError("Invalid workspace CSV manifest")
        source = self.directory / ".generations" / generation
        if not source.is_dir():
            raise ValueError("Workspace CSV snapshot is missing")
        return source

    @staticmethod
    def _read_file(path):
        if not path.exists():
            return [], []
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            fields = reader.fieldnames or []
            if len(fields) != len(set(fields)):
                raise ValueError("Duplicate CSV repository column")
            rows = list(reader)
            if any(None in row or any(value is None for value in row.values()) for row in rows):
                raise ValueError("Malformed CSV repository")
            return rows, fields

    def read(self, table):
        # The manifest rename is atomic. No reader lock or mutable data escapes.
        return self._read_file(self._snapshot() / (_table_name(table) + ".csv"))[0]

    def read_many(self, tables):
        """Read related tables from the same immutable manifest generation."""
        source = self._snapshot()
        return {_table_name(table): self._read_file(source / (_table_name(table) + ".csv"))[0]
                for table in tables}

    @contextmanager
    def transaction(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with self.lock:
            with (self.directory / ".write.lock").open("a+b") as stream:
                stream.seek(0, os.SEEK_END)
                if stream.tell() == 0:
                    stream.write(b"\0")
                    stream.flush()
                deadline = time.monotonic() + 30
                while True:
                    try:
                        stream.seek(0)
                        if os.name == "nt":
                            import msvcrt
                            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                        else:
                            import fcntl
                            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except (OSError, BlockingIOError):
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Workspace repository is busy; retry the operation")
                        time.sleep(0.03)
                try:
                    tx = _Transaction(self)
                    yield tx
                    tx.commit()
                finally:
                    stream.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
