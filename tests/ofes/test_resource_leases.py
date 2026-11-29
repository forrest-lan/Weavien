import pytest
from threading import Event, Thread

from weavien.ofes import (
    ElementManifest, OFESCoordinator, OperationContract, RelationSpec,
)
from weavien.ofes.resource_leases import LeaseState, ResourceLeaseManager


def _active_relation(coordinator=None, composition_id="lease-flow"):
    coordinator = coordinator or OFESCoordinator()
    source = ElementManifest("lease.source", "1", "Lease Source", (
        OperationContract("source.read", {}, {"token": "string"}),
    ))
    target = ElementManifest("lease.target", "1", "Lease Target", (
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


def test_acquire_renew_release_and_exclusive_resource_key():
    coordinator, relation = _active_relation()
    calls = []
    lease = coordinator.acquire_lease(
        relation.id, resource_key="workspace:/tmp/shared",
        owner="lease.source", ttl_seconds=30,
        release_callback=lambda: calls.append("released"),
    )
    assert lease.state == LeaseState.ACTIVE
    assert lease.id in coordinator.coupling_context(relation.id).leases

    with pytest.raises(RuntimeError, match="resource_already_leased"):
        coordinator.acquire_lease(
            relation.id, resource_key="workspace:/tmp/shared",
            owner="lease.target", ttl_seconds=30,
        )
    with pytest.raises(PermissionError, match="lease_owner_mismatch"):
        coordinator.renew_lease(
            relation.id, lease.id, owner="lease.target", ttl_seconds=60,
        )

    renewed = coordinator.renew_lease(
        relation.id, lease.id, owner="lease.source", ttl_seconds=60,
    )
    assert renewed.expires_at > lease.expires_at
    released = coordinator.release_lease(
        relation.id, lease.id, owner="lease.source",
    )
    assert released.state == LeaseState.RELEASED
    assert calls == ["released"]
    assert lease.id not in coordinator.coupling_context(relation.id).leases
    assert coordinator.release_lease(
        relation.id, lease.id, owner="lease.source").state == LeaseState.RELEASED
    assert calls == ["released"]


def test_release_relation_releases_leases_before_decoupling():
    coordinator, relation = _active_relation()
    events = []
    one = coordinator.acquire_lease(
        relation.id, resource_key="resource:one",
        owner="lease.source", ttl_seconds=60,
        release_callback=lambda: events.append("one"),
    )
    two = coordinator.acquire_lease(
        relation.id, resource_key="resource:two",
        owner="lease.target", ttl_seconds=60,
        release_callback=lambda: events.append("two"),
    )
    result = coordinator.release_relation(relation.id)
    assert result.state.value == "decoupled"
    assert set(events) == {"one", "two"}
    assert {x.state for x in coordinator.relation_leases(relation.id)} == {
        LeaseState.RELEASED
    }
    with pytest.raises(KeyError, match="coupling_context_not_found"):
        coordinator.coupling_context(relation.id)


def test_failed_release_keeps_resource_reserved_and_relation_recoverable():
    coordinator, relation = _active_relation()
    should_fail = {"value": True}
    calls = []

    def release_resource():
        calls.append("attempt")
        if should_fail["value"]:
            raise OSError("resource busy")

    lease = coordinator.acquire_lease(
        relation.id, resource_key="resource:fragile",
        owner="lease.source", ttl_seconds=60,
        release_callback=release_resource,
    )
    failed = coordinator.release_relation(relation.id)
    assert failed.state.value == "failed"
    assert failed.error == "resource_release_failed"
    assert coordinator.relation_leases(relation.id)[0].state == LeaseState.RELEASE_FAILED

    other_relation = coordinator.propose_relation(RelationSpec(
        "lease.source", "source.read", "lease.target", "target.use",
        (("token", "token"),), composition_id="other-flow",
    ))
    coordinator.establish_relation(other_relation.id, authorized_by="test-user")
    with pytest.raises(RuntimeError, match="resource_already_leased"):
        coordinator.acquire_lease(
            other_relation.id, resource_key="resource:fragile",
            owner="lease.source", ttl_seconds=60,
        )

    should_fail["value"] = False
    decoupled = coordinator.release_relation(relation.id)
    assert decoupled.state.value == "decoupled"
    assert calls == ["attempt", "attempt"]
    assert coordinator.relation_leases(relation.id)[0].state == LeaseState.RELEASED


def test_expired_lease_runs_release_callback_and_is_removed_from_context():
    now = {"value": 100.0}
    manager = ResourceLeaseManager(clock=lambda: now["value"])
    lease = manager.acquire(
        relation_id="r", composition_id="c", resource_key="rsc",
        owner="element", ttl_seconds=5,
        release_callback=lambda: None,
    )
    now["value"] = 106.0
    with pytest.raises(RuntimeError, match="lease_expired"):
        manager.renew(lease.id, ttl_seconds=10, owner="element")
    expired = manager.reap_expired()
    assert expired[0].id == lease.id
    assert expired[0].state == LeaseState.RELEASED


def test_expiry_release_failure_is_visible_and_retryable():
    now = {"value": 0.0}
    attempts = {"value": 0}

    def callback():
        attempts["value"] += 1
        if attempts["value"] == 1:
            raise RuntimeError("temporary failure")

    manager = ResourceLeaseManager(clock=lambda: now["value"])
    lease = manager.acquire(
        relation_id="r", composition_id="c", resource_key="rsc",
        owner="element", ttl_seconds=1, release_callback=callback,
    )
    now["value"] = 2.0
    expired = manager.reap_expired()
    assert expired[0].state == LeaseState.RELEASE_FAILED
    retried = manager.release(lease.id, owner="element")
    assert retried.state == LeaseState.RELEASED
    assert attempts["value"] == 2


def test_suspend_releases_leases_but_keeps_relation_resumable():
    coordinator, relation = _active_relation()
    calls = []
    lease = coordinator.acquire_lease(
        relation.id, resource_key="resource:suspend",
        owner="lease.source", ttl_seconds=60,
        release_callback=lambda: calls.append("released"),
    )
    suspended = coordinator.suspend_relation(relation.id)
    assert suspended.state.value == "suspended"
    assert calls == ["released"]
    resumed = coordinator.resume_relation(relation.id, authorized=True)
    assert resumed.state.value == "active"
    assert coordinator.relation_leases(relation.id)[0].state == LeaseState.RELEASED


def test_lease_owner_must_be_a_member_of_the_relation():
    coordinator, relation = _active_relation()
    with pytest.raises(PermissionError, match="lease_owner_not_relation_member"):
        coordinator.acquire_lease(
            relation.id, resource_key="resource:foreign",
            owner="unrelated.element", ttl_seconds=10,
        )


def test_invalid_ttl_is_rejected():
    manager = ResourceLeaseManager()
    for ttl in (0, -1, float("inf"), float("nan"), True):
        with pytest.raises(ValueError, match="invalid_lease_ttl"):
            manager.acquire(
                relation_id="r", composition_id="c", resource_key="k",
                owner="e", ttl_seconds=ttl,
            )



def test_unregister_drains_relation_and_releases_leases_without_destroying_other_element():
    coordinator, relation = _active_relation()
    calls = []
    coordinator.acquire_lease(
        relation.id, resource_key="resource:unregister",
        owner="lease.target", ttl_seconds=60,
        release_callback=lambda: calls.append("released"),
    )
    coordinator.unregister("lease.source")
    assert coordinator.relations()[0].state.value == "suspended"
    assert calls == ["released"]
    assert coordinator.relation_leases(relation.id)[0].state == LeaseState.RELEASED
    assert coordinator.manifest("lease.target").id == "lease.target"



def test_concurrent_relation_release_runs_each_resource_callback_once():
    coordinator, relation = _active_relation()
    callback_started = Event()
    allow_callback_finish = Event()
    calls = []

    def callback():
        calls.append("called")
        callback_started.set()
        assert allow_callback_finish.wait(2)

    coordinator.acquire_lease(
        relation.id, resource_key="resource:concurrent",
        owner="lease.source", ttl_seconds=60,
        release_callback=callback,
    )
    results = []
    first = Thread(target=lambda: results.append(
        coordinator.release_relation(relation.id, timeout=3)))
    second = Thread(target=lambda: results.append(
        coordinator.release_relation(relation.id, timeout=3)))
    first.start()
    assert callback_started.wait(1)
    second.start()
    allow_callback_finish.set()
    first.join(3)
    second.join(3)
    assert not first.is_alive() and not second.is_alive()
    assert calls == ["called"]
    assert len(results) == 2
    assert all(result.state.value == "decoupled" for result in results)



def test_failed_resource_cleanup_blocks_relation_resume_until_retry_succeeds():
    coordinator, relation = _active_relation()
    attempts = {"value": 0}

    def cleanup():
        attempts["value"] += 1
        if attempts["value"] == 1:
            raise OSError("busy")

    coordinator.acquire_lease(
        relation.id, resource_key="resource:must-clean",
        owner="lease.source", ttl_seconds=60,
        release_callback=cleanup,
    )
    failed = coordinator.suspend_relation(relation.id)
    assert failed.state.value == "failed"
    with pytest.raises(RuntimeError, match="relation_resources_not_released"):
        coordinator.resume_relation(relation.id, authorized=True)

    suspended = coordinator.suspend_relation(relation.id)
    assert suspended.state.value == "suspended"
    assert attempts["value"] == 2
    assert coordinator.resume_relation(relation.id, authorized=True).state.value == "active"
