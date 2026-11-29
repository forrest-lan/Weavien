"""2.4.0 lease lifecycle: transitions, fencing, retry, persistence, drain."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from weavien.ofes import (
    ElementManifest, LeaseJournal, LeaseState, OFESCoordinator,
    OperationContract, RelationSpec, ResourceLeaseManager,
)


def _active_relation(coordinator=None, composition_id="lease-lifecycle"):
    coordinator = coordinator or OFESCoordinator()
    source = ElementManifest("life.source", "1", "Source", (
        OperationContract("source.read", {}, {"token": "string"}),
    ))
    target = ElementManifest("life.target", "1", "Target", (
        OperationContract("target.use", {"token": "string"}, {"ok": "boolean"}),
    ))
    coordinator.register(source)
    coordinator.register(target)
    relation = coordinator.propose_relation(RelationSpec(
        source.id, "source.read", target.id, "target.use",
        (("token", "token"),), composition_id=composition_id,
    ))
    coordinator.establish_relation(relation.id, authorized_by="test-user")
    return coordinator, relation


def _wire_relation(coordinator):
    source = ElementManifest("life.source", "1", "Source", (
        OperationContract("source.read", {}, {"token": "string"}),
    ))
    target = ElementManifest("life.target", "1", "Target", (
        OperationContract("target.use", {"token": "string"}, {"ok": "boolean"}),
    ))
    coordinator.register(source)
    coordinator.register(target)
    relation = coordinator.propose_relation(RelationSpec(
        source.id, "source.read", target.id, "target.use",
        (("token", "token"),), composition_id="lease-lifecycle",
    ))
    coordinator.establish_relation(relation.id, authorized_by="test-user")
    return relation


def test_lifecycle_states_are_explicit_and_illegal_transitions_rejected():
    now = {"v": 100.0}
    manager = ResourceLeaseManager(clock=lambda: now["v"])
    lease = manager.acquire(relation_id="r", composition_id="c",
                            resource_key="file:/tmp/a", owner="e", ttl_seconds=10)
    assert lease.state == LeaseState.ACTIVE
    requested = manager.request_release(lease.id, owner="e")
    assert requested.state == LeaseState.RELEASE_REQUESTED
    released = manager.release(lease.id, owner="e")
    assert released.state == LeaseState.RELEASED
    assert released.released_at == now["v"]
    with pytest.raises(RuntimeError, match="lease_not_active:released"):
        manager.renew(lease.id, ttl_seconds=10, owner="e")
    with pytest.raises(RuntimeError, match="illegal_lease_transition"):
        manager._replace(released, state=LeaseState.ACTIVE)


def test_expiry_is_not_release_and_renew_loses_to_expiry():
    now = {"v": 1.0}
    manager = ResourceLeaseManager(clock=lambda: now["v"])
    lease = manager.acquire(relation_id="r", composition_id="c",
                            resource_key="k", owner="e", ttl_seconds=1)
    now["v"] = 3.0
    expired = manager.expire(lease.id)
    assert expired.state == LeaseState.EXPIRED
    # Expired is not released: the callback has not run yet.
    assert manager.pending_counts("r")["released"] == 0
    with pytest.raises(RuntimeError, match="lease_expired"):
        manager.renew(lease.id, ttl_seconds=5, owner="e")
    released = manager.release(lease.id, owner="e")
    assert released.state == LeaseState.RELEASED


def test_idempotent_release_runs_callback_once_and_keeps_evidence():
    calls = []
    manager = ResourceLeaseManager()
    lease = manager.acquire(relation_id="r", composition_id="c", resource_key="k",
                            owner="e", ttl_seconds=10,
                            release_callback=lambda: calls.append("x"))
    first = manager.release(lease.id, owner="e")
    second = manager.release(lease.id, owner="e")
    assert first.state == second.state == LeaseState.RELEASED
    assert calls == ["x"]
    assert second.release_attempts == 1
    assert second.release_key == first.release_key


def test_fencing_rejects_stale_generation_and_late_callback():
    manager = ResourceLeaseManager()
    old = manager.acquire(relation_id="r", composition_id="c", resource_key="k",
                          owner="e", ttl_seconds=10)
    manager.release(old.id, owner="e")
    new = manager.acquire(relation_id="r2", composition_id="c", resource_key="k",
                          owner="e", ttl_seconds=10)
    assert new.generation == old.generation + 1
    assert new.fence_token != old.fence_token
    with pytest.raises(PermissionError, match="stale_lease_generation"):
        manager.release(new.id, owner="e", generation=old.generation)
    with pytest.raises(PermissionError, match="stale_lease_generation"):
        manager.renew(new.id, ttl_seconds=5, owner="e", generation=old.generation)
    # A late callback for the old generation can never release the new lease.
    with pytest.raises(PermissionError, match="stale_lease_generation"):
        manager.release(old.id, owner="e", generation=new.generation)
    assert manager.get(new.id).state == LeaseState.ACTIVE


def test_callback_timeout_is_audited_and_retryable():
    attempts = {"n": 0}

    def slow_then_fast():
        attempts["n"] += 1
        if attempts["n"] == 1:
            time.sleep(0.3)

    manager = ResourceLeaseManager(callback_timeout=0.05)
    lease = manager.acquire(relation_id="r", composition_id="c", resource_key="k",
                            owner="e", ttl_seconds=10, release_callback=slow_then_fast)
    failed = manager.release(lease.id, owner="e")
    assert failed.state == LeaseState.RELEASE_FAILED
    assert failed.last_error == "release_callback_timeout"
    outcomes = [row["outcome"] for row in manager.audit_log(lease.id)]
    assert "timeout" in outcomes
    # A timed-out Python thread is not cancelled. A retry must not overlap it,
    # and an unknown external outcome requires explicit owner reconciliation.
    with pytest.raises(RuntimeError, match="still_running|outcome_unknown"):
        manager.release(lease.id, owner="e")
    time.sleep(0.35)
    reconciled = manager.reconcile_timed_out_release(
        lease.id, owner="e", externally_released=False, generation=lease.generation)
    assert reconciled.state == LeaseState.RETRY_PENDING
    retried = manager.retry_due_releases()[0]
    assert retried.state == LeaseState.RELEASED
    assert attempts["n"] == 2


def test_retry_backoff_cap_and_terminal_failure():
    now = {"v": 0.0}
    manager = ResourceLeaseManager(clock=lambda: now["v"],
                                   retry_base_seconds=1.0,
                                   retry_cap_seconds=2.0,
                                   max_release_attempts=3)

    def always_fail():
        raise OSError("busy")

    lease = manager.acquire(relation_id="r", composition_id="c", resource_key="k",
                            owner="e", ttl_seconds=100, release_callback=always_fail)
    first = manager.release(lease.id, owner="e")
    assert first.state == LeaseState.RELEASE_FAILED
    assert first.next_retry_at == pytest.approx(1.0)
    # Not due before the backoff elapses.
    assert manager.retry_due_releases() == ()
    now["v"] = 1.0
    second = manager.retry_due_releases()[0]
    assert second.state == LeaseState.RELEASE_FAILED
    assert second.next_retry_at == pytest.approx(3.0)
    now["v"] = 3.0
    third = manager.retry_due_releases()[0]
    assert third.state == LeaseState.FAILED_TERMINAL
    assert third.terminal is True
    assert manager.retry_due_releases() == ()
    assert manager.get(lease.id).state == LeaseState.FAILED_TERMINAL


def test_unbound_handler_never_reports_released_until_rebound(tmp_path):
    now = {"v": 0.0}
    journal = LeaseJournal(tmp_path / "leases.sqlite3")
    manager = ResourceLeaseManager(clock=lambda: now["v"], journal=journal)
    calls = []
    lease = manager.acquire(relation_id="r", composition_id="c", resource_key="k",
                            owner="e", ttl_seconds=100,
                            release_handler="storage.release",
                            handler_owner="unit.storage")
    waiting = manager.release(lease.id, owner="e")
    assert waiting.state == LeaseState.RETRY_PENDING
    assert waiting.last_error == "release_handler_unbound"
    assert manager.pending_counts("r")["released"] == 0
    manager.register_release_handler(
        "storage.release", lambda descriptor: calls.append(descriptor["resource_key"]),
        owner="unit.storage")
    now["v"] = 1.0
    retried = manager.retry_due_releases()[0]
    assert retried.state == LeaseState.RELEASED
    assert calls == ["k"]
    rows = journal.audit_rows(lease.id)
    assert any(row["outcome"] == "succeeded" for row in rows)


def test_journal_restart_marks_interrupted_release_and_recovers(tmp_path):
    now = {"v": 10.0}
    path = tmp_path / "leases.sqlite3"
    journal = LeaseJournal(path)
    calls = []
    manager = ResourceLeaseManager(clock=lambda: now["v"], journal=journal)
    manager.register_release_handler("storage.release",
                                     lambda descriptor: calls.append(descriptor),
                                     owner="unit.storage")
    lease = manager.acquire(relation_id="rel-1", composition_id="c",
                            resource_key="workspace:/tmp/x", owner="e",
                            ttl_seconds=100, release_handler="storage.release",
                            handler_owner="unit.storage")
    assert journal.load()[0]["state"] == "active"
    # Simulate a crash while the release callback was executing.
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE resource_leases SET state='releasing', callback_state='running' WHERE id=?",
            (lease.id,))

    restarted = ResourceLeaseManager(clock=lambda: now["v"], journal=journal)
    restarted.register_release_handler("storage.release",
                                       lambda descriptor: calls.append(descriptor),
                                       owner="unit.storage")
    report = restarted.restore_from_journal()
    assert report["restored"] == 1
    assert report["interrupted"] == 1
    restored = restarted.get(lease.id)
    assert restored.state == LeaseState.RETRY_PENDING
    assert restored.last_error == "release_callback_outcome_unknown"
    assert restored.generation == lease.generation
    assert restarted.retry_due_releases() == ()
    restarted.reconcile_timed_out_release(
        lease.id, owner="e", externally_released=False, generation=lease.generation)
    released = restarted.retry_due_releases()[0]
    assert released.state == LeaseState.RELEASED
    assert calls and calls[0]["fence_token"] == f"workspace:/tmp/x#{lease.generation}"


def test_restart_never_reports_released_without_rebinding_handler(tmp_path):
    path = tmp_path / "leases.sqlite3"
    journal = LeaseJournal(path)
    manager = ResourceLeaseManager(journal=journal)
    manager.register_release_handler("storage.release", lambda descriptor: None,
                                     owner="unit.storage")
    lease = manager.acquire(relation_id="rel-1", composition_id="c",
                            resource_key="k", owner="e", ttl_seconds=100,
                            release_handler="storage.release", handler_owner="unit.storage")
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE resource_leases SET state='release_requested' WHERE id=?",
                           (lease.id,))
    restarted = ResourceLeaseManager(journal=journal)  # handler deliberately unbound
    report = restarted.restore_from_journal()
    assert report["unboundHandlers"] == 1
    restored = restarted.get(lease.id)
    assert restored.state == LeaseState.RETRY_PENDING
    assert restored.callback_state == "unbound"


def test_concurrent_acquire_of_one_resource_has_exactly_one_winner():
    manager = ResourceLeaseManager()
    barrier = threading.Barrier(6)
    results, errors = [], []

    def worker(index):
        barrier.wait()
        try:
            results.append(manager.acquire(
                relation_id="r", composition_id="c", resource_key="shared",
                owner=f"e{index}", ttl_seconds=10))
        except RuntimeError as exc:
            errors.append(str(exc))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(results) == 1
    assert len(errors) == 5
    assert all("resource_already_leased" in message for message in errors)


# -- coordinator drain protocol -----------------------------------------------

def test_drain_refuses_admission_and_reports_in_flight_evidence():
    coordinator, relation = _active_relation()
    context = coordinator.begin_invocation(relation.id, token="task-1")
    assert context.relation_id == relation.id

    evidence = coordinator.drain_relation(relation.id, timeout=0.2)
    assert evidence["drained"] is False
    assert evidence["reason"] == "in_flight_drain_timeout"
    assert evidence["inFlight"] == 1
    assert evidence["inFlightTokens"] == {"task-1": 1}
    with pytest.raises(RuntimeError, match="relation_not_accepting_tasks:draining"):
        coordinator.begin_invocation(relation.id)

    coordinator.end_invocation(relation.id, token="task-1")
    drained = coordinator.drain_relation(relation.id, timeout=1)
    assert drained["drained"] is True
    assert drained["reason"] == ""
    assert drained["inFlight"] == 0


def test_drain_is_idempotent_and_concurrent_drains_agree():
    coordinator, relation = _active_relation()
    results = []

    def runner():
        results.append(coordinator.drain_relation(relation.id, timeout=5))

    threads = [threading.Thread(target=runner) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(6)
    assert len(results) == 3
    assert all(item["drained"] for item in results)
    assert coordinator.drain_relation(relation.id, timeout=1)["drained"] is True


def test_drain_runs_each_release_callback_before_reporting_drained():
    coordinator, relation = _active_relation()
    calls = []
    coordinator.acquire_lease(relation.id, resource_key="r1", owner="life.source",
                              ttl_seconds=60, release_callback=lambda: calls.append("one"))
    coordinator.acquire_lease(relation.id, resource_key="r2", owner="life.target",
                              ttl_seconds=60, release_callback=lambda: calls.append("two"))
    evidence = coordinator.drain_relation(relation.id, timeout=5)
    assert evidence["drained"] is True
    assert sorted(calls) == ["one", "two"]
    assert evidence["leaseCounts"]["pendingRelease"] == 0
    assert evidence["leaseCounts"]["released"] == 2
    assert coordinator.lease_counts(relation.id)["active"] == 0


def test_drain_with_failed_release_reports_no_success_then_retries():
    now = {"v": 0.0}
    coordinator, relation = _active_relation(OFESCoordinator(clock=lambda: now["v"]))
    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise OSError("busy")

    coordinator.acquire_lease(relation.id, resource_key="fragile",
                              owner="life.source", ttl_seconds=60,
                              release_callback=flaky)
    evidence = coordinator.drain_relation(relation.id, timeout=5)
    assert evidence["drained"] is False
    assert evidence["reason"] == "resource_release_failed"
    assert evidence["failedLeases"]

    now["v"] = 1.0
    retried = coordinator.retry_due_releases()
    assert retried and retried[0].state == LeaseState.RELEASED
    assert coordinator.drain_relation(relation.id, timeout=5)["drained"] is True


def test_force_release_is_audited_and_not_disguised_as_drain():
    coordinator, relation = _active_relation()
    coordinator.begin_invocation(relation.id, token="stuck")
    coordinator.acquire_lease(relation.id, resource_key="held", owner="life.source",
                              ttl_seconds=60, release_callback=lambda: None)
    forced = coordinator.force_release_relation(relation.id, actor="operator",
                                                reason="deadlock in vendor driver")
    assert forced.state.value == "decoupled"
    actions = [event.action for event in coordinator.relation_history(relation.id)]
    assert "forced-release" in actions
    assert coordinator.drain_evidence(relation.id) is None
    assert coordinator.release_relation(relation.id).state.value == "decoupled"
    assert coordinator.relation_leases(relation.id)[0].state == LeaseState.FAILED_TERMINAL
    with pytest.raises(PermissionError, match="forced_release_identity_required"):
        coordinator.force_release_relation(relation.id, actor="")


def test_drain_evidence_is_never_success_while_lease_is_unreleased():
    coordinator, relation = _active_relation()
    coordinator.acquire_lease(relation.id, resource_key="unbound", owner="life.source",
                              ttl_seconds=60, release_handler="storage.release")
    evidence = coordinator.drain_relation(relation.id, timeout=2)
    assert evidence["drained"] is False
    assert evidence["reason"] == "release_pending"
    assert evidence["leaseCounts"]["pendingRelease"] >= 1

def test_journal_schema_migration_is_forward_compatible_and_backed_up(tmp_path):
    import sqlite3
    path = tmp_path / "legacy-leases.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("""CREATE TABLE resource_leases (
            id TEXT PRIMARY KEY, relation_id TEXT NOT NULL,
            composition_id TEXT NOT NULL, resource_key TEXT NOT NULL,
            owner TEXT NOT NULL, acquired_at REAL NOT NULL, expires_at REAL NOT NULL,
            state TEXT NOT NULL, last_error TEXT NOT NULL DEFAULT '',
            release_attempts INTEGER NOT NULL DEFAULT 0)""")
        connection.execute("""INSERT INTO resource_leases VALUES
            ('lease-legacy','rel','comp','k','e',1.0,2.0,'released','',1)""")
    journal = LeaseJournal(path)
    assert journal.schema_version == 2
    assert journal.load()[0]["generation"] == 0
    backup = journal.backup_to(tmp_path / "backup.sqlite3")
    assert Path(backup).is_file()
    with sqlite3.connect(backup) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM resource_leases").fetchone()[0] == 1


def test_two_coordinators_share_journal_evidence_but_not_live_locks(tmp_path):
    """Single-process exclusivity is explicit; the journal is the recovery truth."""
    journal_path = tmp_path / "leases.sqlite3"
    first = OFESCoordinator(lease_journal=LeaseJournal(journal_path))
    _wire_relation(first)
    relation = first.relations()[0]
    lease = first.acquire_lease(relation.id, resource_key="shared-resource",
                                owner="life.source", ttl_seconds=60)
    first.release_lease(relation.id, lease.id, owner="life.source")

    second = OFESCoordinator(lease_journal=LeaseJournal(journal_path))
    report = second.recover_leases()
    assert report["restored"] == 1
    restored = second.get_lease(lease.id)
    assert restored.state == LeaseState.RELEASED
    assert restored.generation == lease.generation
    # Live in-memory exclusivity is per process; this build does not claim a
    # cross-host distributed lock, and the journal records the released truth.
    assert second.lease_counts(relation.id)["released"] == 1


def test_renew_and_expiry_race_never_reports_unreleased_success():
    now = {"v": 0.0}
    manager = ResourceLeaseManager(clock=lambda: now["v"])
    lease = manager.acquire(relation_id="r", composition_id="c", resource_key="k",
                            owner="e", ttl_seconds=1)
    stop = threading.Event()
    outcomes = []

    def renewer():
        while not stop.is_set():
            try:
                outcomes.append(manager.renew(lease.id, ttl_seconds=1, owner="e").state)
            except RuntimeError as exc:
                outcomes.append(str(exc).split(":")[0])

    thread = threading.Thread(target=renewer)
    thread.start()
    for step in range(5):
        now["v"] = float(step)
        time.sleep(0.01)
    now["v"] = 5.0
    stop.set()
    thread.join(5)
    reaped = manager.reap_expired()
    final = manager.get(lease.id)
    assert final.state in (LeaseState.EXPIRED, LeaseState.RELEASED,
                           LeaseState.RELEASE_FAILED)
    if reaped:
        assert reaped[-1].state in (LeaseState.RELEASED, LeaseState.RELEASE_FAILED)
    assert any(item in ("lease_expired", "lease_not_active") for item in outcomes)


def test_journal_persists_callback_owner_and_rejects_wrong_owner(tmp_path):
    path = tmp_path / "leases-owner.sqlite3"
    journal = LeaseJournal(path)
    manager = ResourceLeaseManager(journal=journal)
    lease = manager.acquire(
        relation_id="r", composition_id="c", resource_key="owner-resource",
        owner="element", ttl_seconds=100, release_handler="storage.release",
        handler_owner="unit.storage")
    row = journal.load()[0]
    assert row["callback_owner"] == "unit.storage"

    restarted = ResourceLeaseManager(journal=journal)
    calls = []
    restarted.register_release_handler(
        "storage.release", lambda descriptor: calls.append(descriptor), owner="unit.other")
    restarted.restore_from_journal()
    # A mismatched owner is deliberately not allowed to execute the callback.
    waiting = restarted.release(lease.id, owner="element")
    assert waiting.state == LeaseState.RETRY_PENDING
    assert waiting.callback_state == "unbound"
    assert calls == []


def test_timeout_retry_never_overlaps_still_running_callback():
    started = threading.Event()
    finish = threading.Event()
    active = {"now": 0, "max": 0}
    guard = threading.Lock()

    def callback():
        with guard:
            active["now"] += 1
            active["max"] = max(active["max"], active["now"])
        started.set()
        finish.wait(2)
        with guard:
            active["now"] -= 1

    manager = ResourceLeaseManager(callback_timeout=0.03, retry_base_seconds=0)
    lease = manager.acquire(relation_id="r", composition_id="c",
                            resource_key="slow", owner="e", ttl_seconds=10,
                            release_callback=callback)
    failed = manager.release(lease.id, owner="e")
    assert started.is_set()
    assert failed.state == LeaseState.RELEASE_FAILED
    assert manager.retry_due_releases() == ()
    with pytest.raises(RuntimeError, match="still_running|outcome_unknown"):
        manager.release(lease.id, owner="e")
    assert active["max"] == 1
    finish.set()
    # Even after the callback returns, outcome must be reconciled by its owner.
    import time as _time
    _time.sleep(0.05)
    with pytest.raises(RuntimeError, match="still_running|outcome_unknown"):
        manager.release(lease.id, owner="e")
    manager.reconcile_timed_out_release(lease.id, owner="e",
                                        externally_released=False)
    assert manager.retry_due_releases()[0].state == LeaseState.RELEASED
    assert active["max"] == 1
