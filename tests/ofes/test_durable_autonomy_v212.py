import copy
import json
import sys
from pathlib import Path

import pytest

from weavien.ofes import (DurableCheckpointStore, HMACSnapshotAuthenticator,
                          RecoveryJournal, RecoveryManager)
from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.coordinator import OFESCoordinator, RelationSpec
from weavien.ofes.process import ProcessElement


def make_coordinator():
    c = OFESCoordinator()
    c.register(ElementManifest("a", "1", "A", (OperationContract("read", {}, {"x": "string"}),)))
    c.register(ElementManifest("b", "1", "B", (OperationContract("write", {"x": "string"}, {"ok": "boolean"}),)))
    rel = c.propose_relation(RelationSpec("a", "read", "b", "write", (("x", "x"),)))
    c.establish_relation(rel.id, authorized_by="owner")
    return c


def test_partial_identity_metadata_is_not_downgraded_to_legacy():
    snapshot = make_coordinator().recovery_snapshot()
    snapshot.pop("checkpoint_sequence")
    with pytest.raises(ValueError, match="incomplete_recovery_identity_metadata"):
        RecoveryJournal().save(Path(__file__).parent / "_unused-recovery.json", snapshot)


def test_hmac_journal_authenticates_snapshot_origin_and_requires_key(tmp_path):
    c = make_coordinator(); snapshot = c.recovery_snapshot()
    path = tmp_path / "authenticated.json"
    trusted = RecoveryJournal(HMACSnapshotAuthenticator(b"x" * 32))
    trusted.save(path, snapshot)
    assert trusted.load(path) == snapshot
    with pytest.raises(ValueError, match="authenticator_required"):
        RecoveryJournal().load(path)
    tampered = json.loads(path.read_text())
    tampered["snapshot"]["captured_at"] = "tampered"
    tampered["sha256"] = __import__("hashlib").sha256(
        json.dumps(tampered["snapshot"], sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    path.write_text(json.dumps(tampered))
    with pytest.raises(ValueError, match="authentication_failed"):
        trusted.load(path)


def test_durable_checkpoint_sequence_survives_manager_and_runtime_recreation(tmp_path):
    store_path = tmp_path / "host-state" / "recovery.sqlite3"
    store = DurableCheckpointStore(store_path)
    first_manager = RecoveryManager(checkpoint_store=store, recovery_scope_id="host:weavien")
    first_path = tmp_path / "first.json"
    first_manager.checkpoint(make_coordinator(), first_path)
    first = RecoveryJournal().load(first_path)
    assert first["checkpoint_sequence"] == 1

    # New manager and new coordinator model a process/runtime restart.
    second_manager = RecoveryManager(
        checkpoint_store=DurableCheckpointStore(store_path), recovery_scope_id="host:weavien")
    second_path = tmp_path / "second.json"
    second_manager.checkpoint(make_coordinator(), second_path)
    second = RecoveryJournal().load(second_path)
    assert second["checkpoint_sequence"] == 2
    assert second["runtime_id"] != first["runtime_id"]
    assert store.high_water("host:weavien")[0] == 2

    current = make_coordinator()
    with pytest.raises(ValueError, match="replay_detected"):
        second_manager.restore_proposals(
            current, first, available_element_ids=("a", "b"))


def test_durable_store_rejects_same_sequence_conflicting_digest(tmp_path):
    store = DurableCheckpointStore(tmp_path / "state.sqlite3")
    assert store.reserve_sequence("scope") == 1
    store.check_and_advance("scope", 1, "a" * 64)
    with pytest.raises(ValueError, match="sequence_conflict"):
        DurableCheckpointStore(tmp_path / "state.sqlite3").check_and_advance(
            "scope", 1, "b" * 64)


def test_process_element_fresh_handshake_is_bound_to_current_launch():
    worker = Path(__file__).parent / "fixtures" / "process_knowledge_provider.py"
    element = ProcessElement(
        ElementManifest("weavien.knowledge", "1.0.0", "Process Knowledge", (
            OperationContract("knowledge.discover", {"query": "string", "limit": "integer"},
                              {"results": "array"}),)),
        [sys.executable, "-u", str(worker)], require_fresh_handshake=True)
    try:
        first_session = element.state["session_id"]
        assert first_session
        element.restart()
        assert element.state["session_id"] != first_session
        assert element.is_alive
    finally:
        element.close()


def test_process_element_rejects_stale_handshake_nonce(tmp_path):
    worker = tmp_path / "stale.py"
    worker.write_text(
        "import json\n"
        "print(json.dumps({'type':'ready','element_id':'e','version':'1','session_nonce':'stale'}), flush=True)\n",
        encoding="utf-8")
    manifest = ElementManifest("e", "1", "E", (OperationContract("op", {}, {}),))
    with pytest.raises(RuntimeError, match="fresh_handshake_failed"):
        ProcessElement(manifest, [sys.executable, "-u", str(worker)],
                       require_fresh_handshake=True)


def test_uncommitted_checkpoint_reservation_does_not_destroy_last_good_checkpoint(tmp_path):
    store = DurableCheckpointStore(tmp_path / "state.sqlite3")
    assert store.reserve_sequence("scope") == 1
    store.check_and_advance("scope", 1, "a" * 64)
    # Simulate a crash after allocating the next sequence but before writing it.
    assert store.reserve_sequence("scope") == 2
    store.check_and_advance("scope", 1, "a" * 64)
    assert store.high_water("scope") == (1, "a" * 64)
    with pytest.raises(ValueError, match="sequence_conflict"):
        store.check_and_advance("scope", 1, "b" * 64)


def test_checkpoint_sequence_reservations_are_atomic_across_managers(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    db_path = tmp_path / "shared" / "recovery.sqlite3"
    def allocate(_):
        return DurableCheckpointStore(db_path).reserve_sequence("shared-host")
    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(allocate, range(24)))
    assert sorted(values) == list(range(1, 25))
