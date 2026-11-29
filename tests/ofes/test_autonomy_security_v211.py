import copy
from concurrent.futures import ThreadPoolExecutor

import pytest

from weavien.ofes import (CompositionEngine, CompositionExecutionError,
                          ElementManifest, FunctionalElement, LocalEndpointDirectory,
                          OFESCoordinator, OperationContract, RecoveryManager,
                          RelationSpec)


def pair(*, source_operation=None, source_kwargs=None):
    source_operation = source_operation or OperationContract(
        "source.read", {}, {"value": "string"}, **(source_kwargs or {}))
    source = ElementManifest("source", "1", "Source", (source_operation,),
                             capabilities=("source.capability",), ownership="owner-a")
    target = ElementManifest("target", "1", "Target", (
        OperationContract("target.use", {"value": "string"}, {"ok": "boolean"}),),
                             capabilities=("target.capability",), ownership="owner-b")
    coordinator = OFESCoordinator(); coordinator.register(source); coordinator.register(target)
    relation = coordinator.propose_relation(RelationSpec(
        "source", source_operation.id, "target", "target.use",
        (("value", "value"),), composition_id="secure"))
    coordinator.establish_relation(relation.id, authorized_by="user")
    return coordinator, source, target, relation


def test_authorization_revocation_is_immediate_for_new_work():
    source = ElementManifest("source", "1", "Source", (
        OperationContract("source.read", {}, {"value": "string"},
                          permissions=("source.read",)),))
    target = ElementManifest("target", "1", "Target", (
        OperationContract("target.use", {"value": "string"}, {"ok": "boolean"}),))
    c = OFESCoordinator(); endpoints = LocalEndpointDirectory()
    c.register(source); c.register(target)
    rel = c.propose_relation(RelationSpec(
        "source", "source.read", "target", "target.use", (("value", "value"),),
        composition_id="secure"))
    c.establish_relation(rel.id, authorized_by="user", permissions=("source.read",))
    endpoints.attach(FunctionalElement(source, {"source.read": lambda _p: {"value": "x"}}))
    endpoints.attach(FunctionalElement(target, {"target.use": lambda _p: {"ok": True}}))
    engine = CompositionEngine(c, endpoints)
    assert engine.execute({"source": "source.read", "target": "target.use"}, {},
                          composition_id="secure").status == "completed"
    revoked = c.revoke_relation_authorization(rel.id, actor="user")
    assert revoked.state.value == "paused" and revoked.granted_permissions == ()
    with pytest.raises(PermissionError, match="fresh_authorization"):
        c.resume_relation(rel.id, authorized=True)
    with pytest.raises(ValueError, match="no_active_relations"):
        engine.execute({"source": "source.read", "target": "target.use"}, {},
                       composition_id="secure")
    fresh = c.reauthorize_relation(rel.id, authorized_by="user-2",
                                   permissions=("source.read",))
    assert fresh.state.value == "authorized"
    with pytest.raises(ValueError, match="no_active_relations"):
        engine.execute({"source": "source.read", "target": "target.use"}, {},
                       composition_id="secure")
    c.activate_relation(rel.id, authorized=True)
    assert engine.execute({"source": "source.read", "target": "target.use"}, {},
                          composition_id="secure").status == "completed"


def test_recovery_rejects_changed_owner_capability_version_and_contract():
    old, source, target, _ = pair(); snapshot = old.recovery_snapshot(); manager = RecoveryManager()
    variants = [
        ElementManifest("source", "1", "Source", source.operations,
                        capabilities=source.capabilities, ownership="impostor"),
        ElementManifest("source", "1", "Source", source.operations,
                        capabilities=("changed",), ownership=source.ownership),
        ElementManifest("source", "2", "Source", source.operations,
                        capabilities=source.capabilities, ownership=source.ownership),
        ElementManifest("source", "1", "Source", (
            OperationContract("source.read", {}, {"other": "string"}),),
            capabilities=source.capabilities, ownership=source.ownership),
    ]
    for variant in variants:
        current = OFESCoordinator(); current.register(variant); current.register(target)
        assert manager.restore_proposals(
            current, snapshot, available_element_ids=("source", "target")) == {}

    current = OFESCoordinator(); current.register(source); current.register(target)
    with pytest.raises(ValueError, match="identity_mismatch"):
        current.complete_element_recovery(variants[0])


def test_snapshot_replay_high_water_and_same_snapshot_idempotency():
    old, source, target, relation = pair()
    first = old.recovery_snapshot(); second = old.recovery_snapshot()
    current = OFESCoordinator(); current.register(source); current.register(target)
    manager = RecoveryManager()
    mapping = manager.restore_proposals(
        current, second, available_element_ids=("source", "target"))
    assert mapping[relation.id]
    assert manager.restore_proposals(
        current, second, available_element_ids=("source", "target")) == mapping
    with pytest.raises(ValueError, match="replay_detected"):
        manager.restore_proposals(
            current, first, available_element_ids=("source", "target"))
    conflict = copy.deepcopy(second); conflict["captured_at"] = "changed"
    with pytest.raises(ValueError, match="sequence_conflict"):
        manager.restore_proposals(
            current, conflict, available_element_ids=("source", "target"))


def test_concurrent_duplicate_recovery_creates_one_unprivileged_proposal():
    old, source, target, relation = pair(); snapshot = old.recovery_snapshot()
    current = OFESCoordinator(); current.register(source); current.register(target)
    manager = RecoveryManager()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _index: manager.restore_proposals(
            current, snapshot, available_element_ids=("source", "target")), range(12)))
    assert len({result[relation.id] for result in results}) == 1
    proposals = [x for x in current.relations() if x.created_by.startswith("recovery:")]
    assert len(proposals) == 1 and proposals[0].state.value == "proposed"
    assert proposals[0].granted_permissions == ()


def test_interrupted_recovery_can_resume_without_duplicate_or_activation():
    old, source, target, first = pair()
    target2 = ElementManifest("target2", "1", "Target 2", (
        OperationContract("target2.use", {"value": "string"}, {"ok": "boolean"}),))
    old.register(target2)
    second = old.propose_relation(RelationSpec(
        "source", "source.read", "target2", "target2.use", (("value", "value"),),
        composition_id="secure-2"))
    old.establish_relation(second.id, authorized_by="user")
    snapshot = old.recovery_snapshot()
    current = OFESCoordinator()
    for item in (source, target, target2): current.register(item)
    manager = RecoveryManager(); original = current.propose_relation; calls = []
    def interrupted(spec, **kwargs):
        calls.append(spec.composition_id)
        if len(calls) == 2: raise RuntimeError("injected_recovery_interrupt")
        return original(spec, **kwargs)
    current.propose_relation = interrupted
    with pytest.raises(RuntimeError, match="recovery_interrupt"):
        manager.restore_proposals(
            current, snapshot, available_element_ids=("source", "target", "target2"))
    current.propose_relation = original
    mapping = manager.restore_proposals(
        current, snapshot, available_element_ids=("source", "target", "target2"))
    assert set(mapping) == {first.id, second.id}
    recovered = [x for x in current.relations() if x.created_by.startswith("recovery:")]
    assert len(recovered) == 2
    assert all(x.state.value == "proposed" and not x.granted_permissions for x in recovered)


def test_non_idempotent_timeout_requires_verification_and_is_never_retried():
    calls = []
    operation = OperationContract("source.write", {}, {"value": "string"},
                                  side_effects=True)
    c, source, target, _ = pair(source_operation=operation)
    endpoints = LocalEndpointDirectory()
    def uncertain(_payload):
        calls.append("possibly-committed")
        raise TimeoutError("reply_lost_after_possible_commit")
    endpoints.attach(FunctionalElement(source, {"source.write": uncertain}))
    endpoints.attach(FunctionalElement(target, {"target.use": lambda _p: {"ok": True}}))
    with pytest.raises(CompositionExecutionError) as caught:
        CompositionEngine(c, endpoints).execute(
            {"source": "source.write", "target": "target.use"}, {},
            composition_id="secure", max_retries=5)
    execution = caught.value.execution
    assert calls == ["possibly-committed"]
    assert execution.status == "verification_required"
    assert execution.error["side_effect_state"] == "unknown_requires_provider_verification"
    assert execution.recoverable_node == ""


def test_explicitly_idempotent_side_effect_has_bounded_retry():
    calls = []
    operation = OperationContract("source.write", {}, {"value": "string"},
                                  side_effects=True, idempotent=True)
    c, source, target, _ = pair(source_operation=operation)
    endpoints = LocalEndpointDirectory()
    def flaky(_payload):
        calls.append("attempt")
        if len(calls) == 1: raise TimeoutError("lost reply")
        return {"value": "stable"}
    endpoints.attach(FunctionalElement(source, {"source.write": flaky}))
    endpoints.attach(FunctionalElement(target, {"target.use": lambda _p: {"ok": True}}))
    result = CompositionEngine(c, endpoints).execute(
        {"source": "source.write", "target": "target.use"}, {},
        composition_id="secure", max_retries=1)
    assert calls == ["attempt", "attempt"]
    assert result.executions[0].attempts == 2
