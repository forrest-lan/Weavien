import sys
from pathlib import Path
from threading import Event, Thread

import pytest

from weavien.ofes import (
    CompositionEngine, CompositionExecutionError, ElementHealth,
    ElementManifest, ElementRunState, FunctionalElement, LocalEndpointDirectory,
    OFESCoordinator, OperationContract, RelationSpec, InvocationContext,
)
from weavien.ofes.process import ProcessElement


def manifest(element_id, operation, inputs, outputs, *, side_effects=False,
             idempotent=False):
    return ElementManifest(element_id, "1", element_id, (
        OperationContract(operation, inputs, outputs, side_effects=side_effects,
                          idempotent=idempotent),
    ))


def relation(coordinator, source, source_op, target, target_op, composition):
    item = coordinator.propose_relation(RelationSpec(
        source, source_op, target, target_op, (("value", "value"),),
        composition_id=composition))
    coordinator.establish_relation(item.id, authorized_by="test")
    return item


def test_element_health_and_run_state_are_separate_and_drain_is_safe():
    entered = Event(); release = Event()
    item = manifest("slow", "read", {}, {"value": "string"})

    def handle(_payload):
        entered.set(); assert release.wait(2); return {"value": "ok"}

    endpoint = FunctionalElement(item, {"read": handle})
    worker = Thread(target=lambda: endpoint.invoke("read", {}))
    worker.start(); assert entered.wait(1)
    assert endpoint.state["health"] == "normal"
    assert endpoint.state["run_state"] == "busy"
    endpoint.begin_drain()
    with pytest.raises(RuntimeError, match="not_accepting"):
        endpoint.invoke("read", {})
    release.set(); worker.join(2)
    assert endpoint.wait_drained(0.1)
    endpoint.begin_recovery()
    assert endpoint.state["health"] == "recovering"
    endpoint.complete_recovery()
    assert endpoint.state["run_state"] == "idle"


def test_shared_element_failure_isolates_only_dependent_compositions():
    c = OFESCoordinator()
    shared = manifest("shared", "read", {}, {"value": "string"})
    a = manifest("a", "use", {"value": "string"}, {"done": "boolean"})
    b = manifest("b", "use", {"value": "string"}, {"done": "boolean"})
    independent = manifest("independent", "read", {}, {"value": "string"})
    target = manifest("target", "use", {"value": "string"}, {"done": "boolean"})
    for item in (shared, a, b, independent, target): c.register(item)
    one = relation(c, "shared", "read", "a", "use", "one")
    two = relation(c, "shared", "read", "b", "use", "two")
    other = relation(c, "independent", "read", "target", "use", "other")
    c.report_element_status("shared", health=ElementHealth.CRASHED,
                            run_state=ElementRunState.STOPPED, reason="exit:17")
    states = {x.id: x.state.value for x in c.relations()}
    assert states[one.id] == states[two.id] == "failed"
    assert states[other.id] == "active"
    assert c.element_status("shared").accepting is False


def test_compositions_run_concurrently_and_failure_records_are_independent():
    c = OFESCoordinator(); endpoints = LocalEndpointDirectory()
    for prefix in ("ok", "bad"):
        source = manifest(prefix + ".source", prefix + ".read", {}, {"value": "string"})
        target = manifest(prefix + ".target", prefix + ".use",
                          {"value": "string"}, {"done": "boolean"})
        c.register(source); c.register(target)
        endpoints.attach(FunctionalElement(source, {prefix + ".read":
            (lambda _p, p=prefix: {"value": p})}))
        endpoints.attach(FunctionalElement(target, {prefix + ".use":
            ((lambda _p: (_ for _ in ()).throw(RuntimeError("boom"))) if prefix == "bad"
             else (lambda _p: {"done": True}))}))
        relation(c, source.id, prefix + ".read", target.id, prefix + ".use", prefix)
    engine = CompositionEngine(c, endpoints); results = {}
    def run_ok():
        results["ok"] = engine.execute(
            {"ok.source": "ok.read", "ok.target": "ok.use"}, {}, composition_id="ok")
    thread = Thread(target=run_ok); thread.start()
    with pytest.raises(CompositionExecutionError) as failed:
        engine.execute({"bad.source": "bad.read", "bad.target": "bad.use"}, {},
                       composition_id="bad")
    thread.join(2)
    assert results["ok"].status == "completed"
    assert failed.value.execution.status == "failed"
    assert len(engine.executions()) == 2


def test_retry_requires_read_only_or_explicit_idempotency():
    c = OFESCoordinator(); endpoints = LocalEndpointDirectory(); calls = {"count": 0}
    source = manifest("source", "read", {}, {"value": "string"})
    target = manifest("target", "write", {"value": "string"}, {"done": "boolean"})
    c.register(source); c.register(target); relation(c, "source", "read", "target", "write", "retry")
    def flaky(_payload):
        calls["count"] += 1
        if calls["count"] == 1: raise RuntimeError("temporary")
        return {"value": "ok"}
    endpoints.attach(FunctionalElement(source, {"read": flaky}))
    endpoints.attach(FunctionalElement(target, {"write": lambda _p: {"done": True}}))
    result = CompositionEngine(c, endpoints).execute(
        {"source": "read", "target": "write"}, {}, composition_id="retry", max_retries=1)
    assert result.executions[0].attempts == 2

    side = OperationContract("write", {}, {"value": "string"}, side_effects=True)
    assert side.idempotent is False


def test_cancellation_stops_at_safe_boundary_and_preserves_execution_record():
    c = OFESCoordinator(); endpoints = LocalEndpointDirectory()
    entered = Event(); release = Event(); target_calls = []
    source = manifest("source", "read", {}, {"value": "string"})
    target = manifest("target", "use", {"value": "string"}, {"done": "boolean"})
    c.register(source); c.register(target)
    relation(c, "source", "read", "target", "use", "cancel")
    def source_call(_payload):
        entered.set(); assert release.wait(2); return {"value": "safe"}
    endpoints.attach(FunctionalElement(source, {"read": source_call}))
    endpoints.attach(FunctionalElement(target, {"use": lambda _p:
        target_calls.append(True) or {"done": True}}))
    engine = CompositionEngine(c, endpoints); errors = []
    invocation_id = "cancel-me"
    worker = Thread(target=lambda: _capture_execution_error(errors, lambda: engine.execute(
        {"source": "read", "target": "use"}, {}, composition_id="cancel",
        context=InvocationContext(invocation_id=invocation_id))))
    worker.start(); assert entered.wait(1)
    assert engine.cancel(invocation_id)
    release.set(); worker.join(2)
    assert target_calls == []
    assert errors[0].execution.status == "cancelled"
    assert engine.execution(invocation_id).recoverable_node == "target"


def _capture_execution_error(output, callback):
    try:
        callback()
    except CompositionExecutionError as exc:
        output.append(exc)


def test_process_timeout_duplicate_response_and_restart_handshake():
    fixture = Path(__file__).parent / "fixtures"
    proc_manifest = ElementManifest("weavien.knowledge", "1.0.0", "Knowledge", (
        OperationContract("knowledge.discover", {"query": "string"}, {"results": "array"}),))
    slow = ProcessElement(proc_manifest,
        [sys.executable, "-u", str(fixture / "process_knowledge_slow.py")],
        invocation_timeout=0.05)
    try:
        with pytest.raises(TimeoutError, match="process_element_timeout"):
            slow.invoke("knowledge.discover", {"query": "slow"})
        assert slow.state["health"] == "timed_out"
        slow.restart()
        assert slow.state["health"] == "normal" and slow.is_alive
    finally:
        slow.close()

    duplicate = ProcessElement(proc_manifest,
        [sys.executable, "-u", str(fixture / "process_knowledge_duplicate.py")])
    try:
        assert duplicate.invoke("knowledge.discover", {"query": "one"})["results"][0]["query"] == "one"
        assert duplicate.invoke("knowledge.discover", {"query": "two"})["results"][0]["query"] == "two"
    finally:
        duplicate.close()

    crashed = ProcessElement(proc_manifest,
        [sys.executable, "-u", str(fixture / "process_knowledge_crash.py")])
    try:
        with pytest.raises(RuntimeError, match="process_element_exited"):
            crashed.invoke("knowledge.discover", {"query": "crash"})
        assert crashed.state["health"] == "crashed"
        assert crashed.state["exit_code"] == 17
    finally:
        crashed.close()


def test_recovery_rejoin_checks_identity_and_never_reactivates_relations():
    c = OFESCoordinator()
    source = manifest("source", "read", {}, {"value": "string"})
    target = manifest("target", "use", {"value": "string"}, {"done": "boolean"})
    c.register(source); c.register(target)
    item = relation(c, "source", "read", "target", "use", "recover")
    c.begin_element_recovery("source", reason="crashed")
    assert next(x for x in c.relations() if x.id == item.id).state.value == "failed"
    c.complete_element_recovery(source)
    # Health recovery does not reuse the old grant or activate the relation.
    assert next(x for x in c.relations() if x.id == item.id).state.value == "failed"
    incompatible = ElementManifest("source", "2", "source", source.operations)
    with pytest.raises(ValueError, match="version_mismatch"):
        c.complete_element_recovery(incompatible)
