"""SQLite persistence for OFES resource leases.

Only serializable lease evidence is stored: identifiers, ownership, timestamps,
generation, state and a stable release-handler ID. Callables are never stored.
The owning element rebinds handler IDs after a restart.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 2


class LeaseJournal:
    def __init__(self, path: str | Path, *, busy_timeout_ms: int = 5000):
        self.path = str(Path(path).expanduser())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._busy_timeout_ms = int(busy_timeout_ms)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=max(1.0, self._busy_timeout_ms / 1000))
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms}")
        return conn

    @contextmanager
    def _db(self):
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._db() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("""CREATE TABLE IF NOT EXISTS lease_schema (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                version INTEGER NOT NULL
            )""")
            row = conn.execute("SELECT version FROM lease_schema WHERE id = 1").fetchone()
            if row is None:
                conn.execute("INSERT INTO lease_schema (id, version) VALUES (1, ?)",
                             (SCHEMA_VERSION,))
            conn.execute("""CREATE TABLE IF NOT EXISTS resource_leases (
                id TEXT PRIMARY KEY,
                relation_id TEXT NOT NULL,
                composition_id TEXT NOT NULL,
                resource_key TEXT NOT NULL,
                owner TEXT NOT NULL,
                acquired_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                state TEXT NOT NULL,
                last_error TEXT NOT NULL DEFAULT '',
                release_attempts INTEGER NOT NULL DEFAULT 0,
                generation INTEGER NOT NULL DEFAULT 0,
                version INTEGER NOT NULL DEFAULT 1,
                renewed_at REAL NOT NULL DEFAULT 0,
                release_requested_at REAL,
                released_at REAL,
                next_retry_at REAL,
                callback_id TEXT NOT NULL DEFAULT '',
                callback_owner TEXT NOT NULL DEFAULT '',
                callback_state TEXT NOT NULL DEFAULT 'not_registered',
                terminal INTEGER NOT NULL DEFAULT 0,
                descriptor TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            # Forward-compatible migration for journals created by older builds.
            columns = {item["name"] for item in conn.execute(
                "PRAGMA table_info(resource_leases)")}
            additions = {
                "generation": "INTEGER NOT NULL DEFAULT 0",
                "version": "INTEGER NOT NULL DEFAULT 1",
                "renewed_at": "REAL NOT NULL DEFAULT 0",
                "release_requested_at": "REAL",
                "released_at": "REAL",
                "next_retry_at": "REAL",
                "callback_id": "TEXT NOT NULL DEFAULT ''",
                "callback_owner": "TEXT NOT NULL DEFAULT ''",
                "callback_state": "TEXT NOT NULL DEFAULT 'not_registered'",
                "terminal": "INTEGER NOT NULL DEFAULT 0",
                "descriptor": "TEXT NOT NULL DEFAULT '{}'",
                # SQLite rejects non-constant defaults in ALTER TABLE; the new
                # column is filled by the next save.
                "updated_at": "TEXT NOT NULL DEFAULT ''",
            }
            for name, declaration in additions.items():
                if name not in columns:
                    conn.execute(
                        f"ALTER TABLE resource_leases ADD COLUMN {name} {declaration}")
            conn.execute("""CREATE TABLE IF NOT EXISTS lease_release_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lease_id TEXT NOT NULL,
                attempt INTEGER NOT NULL,
                outcome TEXT NOT NULL,
                error TEXT NOT NULL DEFAULT '',
                callback_id TEXT NOT NULL DEFAULT '',
                generation INTEGER NOT NULL DEFAULT 0,
                timestamp REAL NOT NULL
            )""")
            conn.execute("""CREATE INDEX IF NOT EXISTS idx_lease_relation
                ON resource_leases(relation_id, state)""")
            conn.execute("""CREATE INDEX IF NOT EXISTS idx_lease_audit
                ON lease_release_audit(lease_id, id)""")
            conn.execute("UPDATE lease_schema SET version = ? WHERE id = 1",
                         (SCHEMA_VERSION,))

    @property
    def schema_version(self) -> int:
        with self._db() as conn:
            row = conn.execute("SELECT version FROM lease_schema WHERE id = 1").fetchone()
        return int(row["version"]) if row else 0

    def save(self, lease, *, action: str = "") -> None:
        now = datetime.now(timezone.utc).isoformat()
        descriptor = {
            "relation_id": lease.relation_id, "composition_id": lease.composition_id,
            "resource_key": lease.resource_key, "owner": lease.owner,
            "generation": lease.generation, "fence_token": lease.fence_token,
        }
        with self._db() as conn:
            conn.execute("""INSERT INTO resource_leases (
                id, relation_id, composition_id, resource_key, owner, acquired_at,
                expires_at, state, last_error, release_attempts, generation, version,
                renewed_at, release_requested_at, released_at, next_retry_at,
                callback_id, callback_owner, callback_state, terminal, descriptor, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                state=excluded.state, last_error=excluded.last_error,
                release_attempts=excluded.release_attempts,
                expires_at=excluded.expires_at, version=excluded.version,
                renewed_at=excluded.renewed_at,
                release_requested_at=excluded.release_requested_at,
                released_at=excluded.released_at,
                next_retry_at=excluded.next_retry_at,
                callback_owner=excluded.callback_owner,
                callback_state=excluded.callback_state,
                terminal=excluded.terminal, descriptor=excluded.descriptor,
                updated_at=excluded.updated_at""", (
                lease.id, lease.relation_id, lease.composition_id, lease.resource_key,
                lease.owner, lease.acquired_at, lease.expires_at, lease.state.value,
                lease.last_error, lease.release_attempts, lease.generation, lease.version,
                lease.renewed_at, lease.release_requested_at, lease.released_at,
                lease.next_retry_at, lease.callback_id, lease.callback_owner,
                lease.callback_state, int(bool(lease.terminal)),
                json.dumps(descriptor, ensure_ascii=False, sort_keys=True), now,
            ))

    def load(self) -> list[dict]:
        with self._db() as conn:
            rows = conn.execute(
                "SELECT * FROM resource_leases ORDER BY acquired_at, id").fetchall()
        return [dict(row) for row in rows]

    def record_audit(self, row: dict) -> None:
        with self._db() as conn:
            conn.execute("""INSERT INTO lease_release_audit
                (lease_id, attempt, outcome, error, callback_id, generation, timestamp)
                VALUES (?,?,?,?,?,?,?)""", (
                str(row.get("lease_id") or ""), int(row.get("attempt") or 0),
                str(row.get("outcome") or ""), str(row.get("error") or ""),
                str(row.get("callback_id") or ""), int(row.get("generation") or 0),
                float(row.get("timestamp") or 0.0),
            ))

    def audit_rows(self, lease_id: str | None = None, *, limit: int = 200) -> list[dict]:
        limit = max(1, min(int(limit), 5000))
        with self._db() as conn:
            if lease_id is None:
                rows = conn.execute(
                    "SELECT * FROM lease_release_audit ORDER BY id DESC LIMIT ?",
                    (limit,)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM lease_release_audit WHERE lease_id=? ORDER BY id DESC LIMIT ?",
                    (str(lease_id), limit)).fetchall()
        return [dict(row) for row in rows]

    def backup_to(self, destination: str | Path) -> str:
        """Consistent copy before schema migration or operator rollback."""
        target = Path(destination).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        source = self._connect()
        try:
            copy = sqlite3.connect(str(target))
            try:
                source.backup(copy)
            finally:
                copy.close()
        finally:
            source.close()
        return str(target)

    def close(self) -> None:
        # Connections are short lived; nothing to keep open.
        return None