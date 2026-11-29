from threading import Event, Thread
from time import sleep

import pytest

from weavien.ofes import (CompositionEngine, CompositionExecutionError,
                          ElementManifest, FunctionalElement, InvocationContext,
                          LocalEndpointDirectory, OFESCoordinator, OperationContract,
                          RecoveryManager, RelationSpec)


def element(element_id, operation, inputs, outputs):
    return ElementManifest(element_id, "1", element_id, (
        OperationContract(operation, inputs, outputs),))


def connect(c, source, source_op, target, target_op, composition):
    relation = c.propose_relation(RelationSpec(
        source, source_op, target, target_op, (("value", "value"),),
        composition_id=composition))
    c.establish_relation(relation.id, authorized_by="test")
    return relation


def test_chain_middle_failure_preserves_partial_output_and_unrelated_composition():
    c = OFESCoordinator(); endpoints = LocalEndpointDirectory()
    manifests = [
        element("a", "a.read", {}, {"value": "string"}),
        element("b", "b.use", {"value": "string"}, {"value": "string"}),
        element("c", "c.use", {"value": "string"}, {"done": "boolean"}),
        element("x", "x.read", {}, {"value": "string"}),
        element("y", "y.use", {"value": "string"}, {"done": "boolean"}),
    ]
    for item in manifests: c.register(item)
    connect(c, "a", "a.read", "b", "b.use", "chain")
    connect(c, "b", "b.use", "c", "c.use", "chain")
    connect(c, "x", "x.read", "y", "y.use", "other")
    calls = []
    endpoints.attach(FunctionalElement(manifests[0], {"a.read": lambda _p: {"value": "a"}}))
    endpoints.attach(FunctionalElement(manifests[1], {"b.use": lambda _p:
        (_ for _ in ()).throw(RuntimeError("b_failed"))}))
    endpoints.attach(FunctionalElement(manifests[2], {"c.use": lambda _p:
        calls.append("c") or {"done": True}}))
    endpoints.attach(FunctionalElement(manifests[3], {"x.read": lambda _p: {"value": "x"}}))
    endpoints.attach(FunctionalElement(manifests[4], {"y.use": lambda _p: {"done": True}}))
    engine = CompositionEngine(c, endpoints)
    with pytest.raises(CompositionExecutionError) as caught:
        engine.execute({"a": "a.read", "b": "b.use", "c": "c.use"}, {},
                       composition_id="chain", max_retries=0)
    failed = caught.value.execution
    assert [x.element_id for x in failed.executions] == ["a"]
    assert failed.error["element_id"] == failed.recoverable_node == "b"
    assert failed.status == "failed" and calls == []
    other = engine.execute({"x": "x.read", "y": "y.use"}, {}, composition_id="other")
    assert other.status == "completed"


def test_cancel_and_timeout_do_not_cross_composition_boundaries():
    c = OFESCoordinator(); endpoints = LocalEndpointDirectory(); entered = Event()
    for prefix in ("cancel", "timeout", "ok"):
        source = element(prefix + ".s", prefix + ".read", {}, {"value": "string"})
        target = element(prefix + ".t", prefix + ".use", {"value": "string"},
                         {"done": "boolean"})
        c.register(source); c.register(target)
        def source_handler(_payload, p=prefix):
            if p == "cancel": entered.set(); sleep(0.03)
            elif p == "timeout": sleep(0.02)
            return {"value": p}
        endpoints.attach(FunctionalElement(source, {prefix + ".read": source_handler}))
        endpoints.attach(FunctionalElement(target, {prefix + ".use": lambda _p: {"done": True}}))
        connect(c, source.id, prefix + ".read", target.id, prefix + ".use", prefix)
    engine = CompositionEngine(c, endpoints); results = {}; errors = {}

    def run(name, timeout=None):
        try:
            results[name] = engine.execute(
                {name + ".s": name + ".read", name + ".t": name + ".use"}, {},
                composition_id=name, context=InvocationContext(invocation_id=name),
                timeout=timeout)
        except CompositionExecutionError as exc:
            errors[name] = exc.execution

    threads = [Thread(target=run, args=("cancel",)),
               Thread(target=run, args=("timeout", 0.005)),
               Thread(target=run, args=("ok",))]
    for thread in threads: thread.start()
    assert entered.wait(1); assert engine.cancel("cancel")
    for thread in threads: thread.join(2)
    assert errors["cancel"].status == "cancelled"
    assert errors["timeout"].status == "timed_out"
    assert results["ok"].status == "completed"
    assert engine.running_execution_ids() == ()


def test_shared_element_failure_scope_and_recovery_rebuild_only_required_relation():
    old = OFESCoordinator()
    shared = element("shared", "shared.read", {}, {"value": "string"})
    one = element("one", "one.use", {"value": "string"}, {"done": "boolean"})
    two = element("two", "two.use", {"value": "string"}, {"done": "boolean"})
    independent = element("independent", "independent.read", {}, {"value": "string"})
    target = element("target", "target.use", {"value": "string"}, {"done": "boolean"})
    for item in (shared, one, two, independent, target): old.register(item)
    r1 = connect(old, "shared", "shared.read", "one", "one.use", "one")
    r2 = connect(old, "shared", "shared.read", "two", "two.use", "two")
    safe = connect(old, "independent", "independent.read", "target", "target.use", "safe")
    snapshot = old.recovery_snapshot()
    old.report_element_status("shared", health="crashed", run_state="stopped", reason="fault")
    states = {x.id: x.state.value for x in old.relations()}
    assert states[r1.id] == states[r2.id] == "failed" and states[safe.id] == "active"

    # Only members currently present and contract-compatible may be rebuilt.
    current = OFESCoordinator()
    for item in (shared, one): current.register(item)
    mapping = RecoveryManager().restore_proposals(
        current, snapshot, available_element_ids=("shared", "one"))
    assert set(mapping) == {r1.id}
    proposal = next(x for x in current.relations() if x.id == mapping[r1.id])
    assert proposal.state.value == "proposed" and proposal.granted_permissions == ()
