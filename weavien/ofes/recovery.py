"""Conservative recovery evidence, planning and proposal reconstruction.

No Element restart, external cleanup, implicit permission restoration or
automatic activation is performed here.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkstemp
from threading import RLock
from typing import Any, Iterable, Mapping


def _encode(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _validate(snapshot: Mapping[str, Any]) -> None:
    if not isinstance(snapshot, dict) or snapshot.get("snapshot_version") != 1:
        raise ValueError("invalid_recovery_snapshot_version")
    for key in ("manifests", "relations", "leases"):
        if not isinstance(snapshot.get(key), list):
            raise ValueError(f"invalid_recovery_{key}")
    if "faults" in snapshot and not isinstance(snapshot["faults"], list):
        raise ValueError("invalid_recovery_faults")
    # New-format identity metadata is an atomic pair. A partial pair must never
    # silently downgrade to the legacy compatibility path.
    has_runtime = "runtime_id" in snapshot
    has_sequence = "checkpoint_sequence" in snapshot
    if has_runtime != has_sequence:
        raise ValueError("incomplete_recovery_identity_metadata")
    if has_runtime and (not isinstance(snapshot["runtime_id"], str)
            or not snapshot["runtime_id"]):
        raise ValueError("invalid_recovery_runtime_id")
    if has_sequence and (isinstance(snapshot["checkpoint_sequence"], bool)
            or not isinstance(snapshot["checkpoint_sequence"], int)
            or snapshot["checkpoint_sequence"] < 1):
        raise ValueError("invalid_recovery_checkpoint_sequence")
    for manifest in snapshot["manifests"]:
        if (not isinstance(manifest, dict)
                or not isinstance(manifest.get("element_id"), str)
                or not isinstance(manifest.get("version"), str)):
            raise ValueError("invalid_recovery_manifest")
    relation_ids = set()
    for x in snapshot["relations"]:
        if not isinstance(x, dict) or not isinstance(x.get("relation_id"), str):
            raise ValueError("invalid_recovery_relation")
        if x["relation_id"] in relation_ids:
            raise ValueError("duplicate_recovery_relation")
        relation_ids.add(x["relation_id"])
        for field in ("source_element", "target_element", "source_operation", "target_operation"):
            if not isinstance(x.get(field), str) or not x[field]:
                raise ValueError("invalid_recovery_relation_endpoint")
        pairs = x.get("field_map")
        if not isinstance(pairs, list) or any(not isinstance(pair, list) or len(pair) != 2
            or any(not isinstance(v, str) or not v for v in pair) for pair in pairs):
            raise ValueError("invalid_recovery_field_map")
        permissions = x.get("permissions", [])
        if not isinstance(permissions, list) or any(not isinstance(v, str) for v in permissions):
            raise ValueError("invalid_recovery_permissions")
    for x in snapshot["leases"]:
        if not isinstance(x, dict) or any(not isinstance(x.get(k), str)
            for k in ("id", "relation_id", "resource_key", "owner", "state")):
            raise ValueError("invalid_recovery_lease")


@dataclass(frozen=True)
class RecoveryFinding:
    kind: str
    subject_id: str
    severity: str
    detail: str


@dataclass(frozen=True)
class RecoveryPlan:
    findings: tuple[RecoveryFinding, ...]

    @property
    def blocked(self) -> bool:
        return any(x.severity == "blocked" for x in self.findings)

    def as_dict(self) -> dict[str, Any]:
        return {"blocked": self.blocked,
                "findings": [x.__dict__.copy() for x in self.findings]}


class HMACSnapshotAuthenticator:
    """Host-keyed snapshot authentication. The key is never stored in the journal."""

    def __init__(self, key: bytes):
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("recovery_authentication_key_must_be_at_least_32_bytes")
        self._key = bytes(key)

    def sign(self, snapshot: Mapping[str, Any]) -> str:
        return hmac.new(self._key, _encode(snapshot), hashlib.sha256).hexdigest()

    def verify(self, snapshot: Mapping[str, Any], signature: str) -> bool:
        return isinstance(signature, str) and hmac.compare_digest(self.sign(snapshot), signature)


class DurableCheckpointStore:
    """SQLite-backed atomic anti-replay high-water store.

    `scope_id` is a stable host-owned recovery domain, not a process/runtime ID.
    The database must be stored in a host-protected location. SQLite serializes
    writers across threads and processes; it does not itself authenticate callers.
    """

    def __init__(self, path: str | os.PathLike, *, busy_timeout_ms: int = 5000):
        self.path = str(path)
        if isinstance(busy_timeout_ms, bool) or not isinstance(busy_timeout_ms, int) or busy_timeout_ms < 1:
            raise ValueError("invalid_checkpoint_busy_timeout")
        self.busy_timeout_ms = busy_timeout_ms
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        db = self._connect()
        try:
            # Changing journal mode is a database-wide operation and can return
            # SQLITE_BUSY when several fresh processes construct a store at once.
            # First read the current mode; only migrate a non-WAL database. Retry
            # that one-time transition within the caller's configured busy budget.
            deadline = time.monotonic() + self.busy_timeout_ms / 1000
            while True:
                try:
                    mode = str(db.execute("PRAGMA journal_mode").fetchone()[0]).lower()
                    if mode != "wal":
                        db.execute("PRAGMA journal_mode=WAL")
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                        raise
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.02)
            db.execute("CREATE TABLE IF NOT EXISTS recovery_highwater ("
                       "scope_id TEXT PRIMARY KEY, sequence INTEGER NOT NULL, digest TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS recovery_sequences ("
                       "scope_id TEXT PRIMARY KEY, sequence INTEGER NOT NULL)")
        finally:
            db.close()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=self.busy_timeout_ms / 1000,
                             isolation_level=None)
        db.execute("PRAGMA busy_timeout=%d" % self.busy_timeout_ms)
        return db

    def reserve_sequence(self, scope_id: str) -> int:
        """Atomically allocate a monotonic checkpoint sequence for a stable scope."""
        if not isinstance(scope_id, str) or not scope_id.strip():
            raise ValueError("recovery_scope_id_required")
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT sequence FROM recovery_sequences WHERE scope_id=?",
                             (scope_id,)).fetchone()
            high = db.execute("SELECT sequence FROM recovery_highwater WHERE scope_id=?",
                              (scope_id,)).fetchone()
            current = max(row[0] if row else 0, high[0] if high else 0)
            next_value = current + 1
            db.execute("INSERT INTO recovery_sequences(scope_id, sequence) VALUES(?,?) "
                       "ON CONFLICT(scope_id) DO UPDATE SET sequence=excluded.sequence",
                       (scope_id, next_value))
            db.commit()
            return next_value
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def check_and_advance(self, scope_id: str, sequence: int, digest: str) -> None:
        if not isinstance(scope_id, str) or not scope_id.strip():
            raise ValueError("recovery_scope_id_required")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise ValueError("invalid_checkpoint_sequence")
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            reserved = db.execute("SELECT sequence FROM recovery_sequences WHERE scope_id=?",
                                  (scope_id,)).fetchone()
            if reserved is None or sequence > reserved[0]:
                db.rollback()
                raise ValueError("recovery_checkpoint_not_reserved")
            row = db.execute("SELECT sequence, digest FROM recovery_highwater WHERE scope_id=?",
                             (scope_id,)).fetchone()
            if row is not None:
                previous_sequence, previous_digest = row
                if sequence < previous_sequence:
                    db.rollback()
                    raise ValueError("recovery_snapshot_replay_detected")
                if sequence == previous_sequence and digest != previous_digest:
                    db.rollback()
                    raise ValueError("recovery_snapshot_sequence_conflict")
            committed_sequence = row[0] if row else 0
            # A newer sequence may have been reserved by a checkpoint that
            # crashed before publication. Keep the last committed checkpoint
            # usable; only the latest reservation may advance the high-water.
            if sequence > committed_sequence and sequence != reserved[0]:
                db.rollback()
                raise ValueError("recovery_checkpoint_reservation_stale")
            if row is None or sequence > row[0]:
                db.execute("INSERT INTO recovery_highwater(scope_id, sequence, digest) VALUES(?,?,?) "
                           "ON CONFLICT(scope_id) DO UPDATE SET sequence=excluded.sequence, digest=excluded.digest",
                           (scope_id, sequence, digest))
            db.commit()
        except BaseException:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def high_water(self, scope_id: str) -> tuple[int, str] | None:
        db = self._connect()
        try:
            row = db.execute("SELECT sequence, digest FROM recovery_highwater WHERE scope_id=?",
                             (scope_id,)).fetchone()
            return tuple(row) if row else None
        finally:
            db.close()


class RecoveryJournal:
    """Atomic checksum-protected evidence; optional HMAC authenticates its origin."""

    def __init__(self, authenticator: HMACSnapshotAuthenticator | None = None):
        self.authenticator = authenticator

    def save(self, path: str | os.PathLike, snapshot: Mapping[str, Any]) -> str:
        _validate(snapshot)
        body = dict(snapshot)
        envelope = {"journal_schema_version": 1, "snapshot": body,
                    "sha256": hashlib.sha256(_encode(body)).hexdigest()}
        if self.authenticator is not None:
            envelope["hmac_sha256"] = self.authenticator.sign(body)
        content = _encode(envelope) + b"\n"
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = mkstemp(prefix=".ofes-recovery-", suffix=".tmp", dir=destination.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, destination)
            # Persist the directory entry where the platform supports it.
            try:
                dir_fd = os.open(destination.parent, os.O_RDONLY)
                try: os.fsync(dir_fd)
                finally: os.close(dir_fd)
            except (OSError, AttributeError):
                pass
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return hashlib.sha256(content).hexdigest()

    def load(self, path: str | os.PathLike) -> dict[str, Any]:
        try:
            envelope = json.loads(Path(path).read_text(encoding="utf-8"))
        except (ValueError, OSError, UnicodeError) as exc:
            raise ValueError("recovery_journal_unreadable") from exc
        if not isinstance(envelope, dict) or envelope.get("journal_schema_version") != 1:
            raise ValueError("recovery_journal_schema_unsupported")
        snapshot = envelope.get("snapshot")
        if not isinstance(snapshot, dict) or envelope.get("sha256") != hashlib.sha256(_encode(snapshot)).hexdigest():
            raise ValueError("recovery_journal_checksum_mismatch")
        signature = envelope.get("hmac_sha256")
        if self.authenticator is not None:
            if not self.authenticator.verify(snapshot, signature):
                raise ValueError("recovery_journal_authentication_failed")
        elif signature is not None:
            raise ValueError("recovery_journal_authenticator_required")
        _validate(snapshot)
        return snapshot


class RecoveryManager:
    """Advisory recovery flow. No authority to restart, cleanup or activate."""

    def __init__(self, journal: RecoveryJournal | None = None, *,
                 checkpoint_store: DurableCheckpointStore | None = None,
                 recovery_scope_id: str | None = None):
        self.journal = journal or RecoveryJournal()
        if checkpoint_store is not None and not recovery_scope_id:
            raise ValueError("durable_recovery_scope_id_required")
        self.checkpoint_store = checkpoint_store
        self.recovery_scope_id = recovery_scope_id
        # Runtime-local anti-replay high-water marks. Durable protection still
        # requires the host to protect its journal and recovery metadata.
        self._latest_snapshots: dict[str, tuple[int, str]] = {}
        self._lock = RLock()

    def checkpoint(self, coordinator, path: str | os.PathLike) -> str:
        snapshot = coordinator.recovery_snapshot()
        if self.checkpoint_store is not None:
            snapshot["checkpoint_sequence"] = self.checkpoint_store.reserve_sequence(
                self.recovery_scope_id)
        digest = hashlib.sha256(_encode(snapshot)).hexdigest()
        result = self.journal.save(path, snapshot)
        if self.checkpoint_store is not None:
            self.checkpoint_store.check_and_advance(
                self.recovery_scope_id, snapshot["checkpoint_sequence"], digest)
        return result

    def create_plan(self, snapshot: Mapping[str, Any], *,
                    available_element_ids: Iterable[str],
                    current_manifests: Mapping[str, Any] | None = None) -> RecoveryPlan:
        _validate(snapshot)
        available = set(available_element_ids)
        findings = []
        known_relations = {x["relation_id"] for x in snapshot["relations"]}
        for x in snapshot["manifests"]:
            if x["element_id"] not in available:
                findings.append(RecoveryFinding("element_missing", x["element_id"],
                    "blocked", "Element provider must decide how to restore its own service"))
            elif current_manifests is not None:
                current = current_manifests.get(x["element_id"])
                if current is None or current.version != x["version"]:
                    findings.append(RecoveryFinding(
                        "element_identity_or_version_mismatch", x["element_id"],
                        "blocked", "Recovered provider identity/version must be reviewed"))
                elif (x.get("ownership", current.ownership) != current.ownership
                      or tuple(x.get("capabilities", current.declared_capabilities))
                      != tuple(current.declared_capabilities)
                      or x.get("operations") and
                      self._manifest_signature(current) != self._row_signature(x)):
                    findings.append(RecoveryFinding(
                        "element_capability_contract_mismatch", x["element_id"],
                        "blocked", "Recovered capability contract differs from checkpoint"))
        for x in snapshot["relations"]:
            if x["state"] in ("decoupled", "dissolved"):
                continue
            missing = sorted({x["source_element"], x["target_element"]} - available)
            if missing:
                findings.append(RecoveryFinding("relation_missing_member", x["relation_id"],
                    "blocked", "Missing: " + ",".join(missing)))
            else:
                findings.append(RecoveryFinding("relation_requires_fresh_authorization",
                    x["relation_id"], "review", "Contract revalidation and fresh consent required"))
        for lease in snapshot["leases"]:
            if lease["state"] == "released":
                continue
            kind = ("orphan_resource_candidate" if lease["relation_id"] not in known_relations
                    else "resource_reconciliation_required")
            findings.append(RecoveryFinding(kind, lease["id"], "blocked",
                "Provider must verify resource ownership and cleanup; callbacks not restored"))
        for fault in snapshot.get("faults", ()):
            if isinstance(fault, dict) and isinstance(fault.get("element_id"), str):
                findings.append(RecoveryFinding(
                    "historical_element_fault", fault["element_id"], "review",
                    str(fault.get("health") or "unknown") + ":" + str(fault.get("reason") or "")))
        return RecoveryPlan(tuple(findings))

    def load_plan(self, path: str | os.PathLike, *,
                  available_element_ids: Iterable[str]) -> RecoveryPlan:
        return self.create_plan(self.journal.load(path), available_element_ids=available_element_ids)

    def restore_proposals(self, coordinator, snapshot: Mapping[str, Any], *,
                          available_element_ids: Iterable[str]) -> dict[str, str]:
        """Create *only* unprivileged proposals, refusing unresolved resources."""
        with self._lock:
            return self._restore_proposals(
                coordinator, snapshot,
                available_element_ids=tuple(available_element_ids))

    def _restore_proposals(self, coordinator, snapshot: Mapping[str, Any], *,
                           available_element_ids: Iterable[str]) -> dict[str, str]:
        _validate(snapshot)
        self._check_replay(snapshot)
        available = set(available_element_ids)
        active_leases = {x["relation_id"] for x in snapshot["leases"]
                         if x["state"] != "released"}
        existing = {x.created_by.removeprefix("recovery:"): x
                    for x in coordinator.relations(include_dissolved=True)
                    if x.created_by.startswith("recovery:")}
        from .coordinator import RelationSpec
        manifest_rows = {x["element_id"]: x for x in snapshot["manifests"]}
        compatible = set()
        for element_id in available:
            row = manifest_rows.get(element_id)
            if row is None:
                continue
            try:
                current = coordinator.manifest(element_id)
            except KeyError:
                continue
            if current.version != row["version"]:
                continue
            if row.get("ownership", current.ownership) != current.ownership:
                continue
            if tuple(row.get("capabilities", current.declared_capabilities)) != tuple(
                    current.declared_capabilities):
                continue
            if row.get("operations") and self._manifest_signature(current) != self._row_signature(row):
                continue
            compatible.add(element_id)
        output = {}
        for row in snapshot["relations"]:
            old_id = row["relation_id"]
            if row["state"] in ("decoupled", "dissolved"):
                continue
            if old_id in active_leases:
                continue
            if not {row["source_element"], row["target_element"]}.issubset(compatible):
                continue
            spec = RelationSpec(row["source_element"], row["source_operation"],
                row["target_element"], row["target_operation"],
                tuple(tuple(x) for x in row["field_map"]),
                row.get("purpose") or "composition", tuple(row.get("permissions", ())),
                row.get("composition_id") or "")
            if old_id in existing:
                if existing[old_id].spec != spec:
                    raise ValueError("recovery_proposal_conflict")
                output[old_id] = existing[old_id].id
            else:
                proposal = coordinator.propose_relation(spec, created_by="recovery:" + old_id)
                output[old_id] = proposal.id
        return output

    def reauthorize(self, coordinator, relation_id: str, *, authorized_by: str,
                    permissions: tuple[str, ...]):
        return coordinator.reauthorize_relation(relation_id, authorized_by=authorized_by,
                                                permissions=permissions)

    @staticmethod
    def _manifest_signature(manifest) -> tuple:
        return tuple(sorted((
            op.id, tuple(sorted(op.inputs.items())), tuple(sorted(op.outputs.items())),
            tuple(op.permissions), bool(op.side_effects), bool(op.idempotent),
        ) for op in manifest.operations))

    @staticmethod
    def _row_signature(row: Mapping[str, Any]) -> tuple:
        return tuple(sorted((
            op.get("id"), tuple(sorted(dict(op.get("inputs", {})).items())),
            tuple(sorted(dict(op.get("outputs", {})).items())),
            tuple(op.get("permissions", ())), bool(op.get("side_effects", False)),
            bool(op.get("idempotent", False)),
        ) for op in row.get("operations", ())))

    def _check_replay(self, snapshot: Mapping[str, Any]) -> None:
        runtime_id = snapshot.get("runtime_id")
        sequence = snapshot.get("checkpoint_sequence")
        if runtime_id is None or sequence is None:
            return  # v2.0.3/v2.1.0 legacy snapshot compatibility
        digest = hashlib.sha256(_encode(snapshot)).hexdigest()
        if self.checkpoint_store is not None:
            self.checkpoint_store.check_and_advance(self.recovery_scope_id, sequence, digest)
        previous = self._latest_snapshots.get(runtime_id)
        if previous is not None:
            previous_sequence, previous_digest = previous
            if sequence < previous_sequence:
                raise ValueError("recovery_snapshot_replay_detected")
            if sequence == previous_sequence and digest != previous_digest:
                raise ValueError("recovery_snapshot_sequence_conflict")
        if previous is None or sequence > previous[0]:
            self._latest_snapshots[runtime_id] = (sequence, digest)
