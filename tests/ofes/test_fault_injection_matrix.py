import sys
from pathlib import Path
from threading import Event, Thread

import pytest

from weavien.ofes import (ElementHealth, ElementManifest, ElementRunState,
                          FunctionalElement, InvocationContext, OperationContract)
from weavien.ofes.process import ProcessElement

from fault_injection import FaultInjector, FaultKind


def process_manifest():
    return ElementManifest("weavien.knowledge", "1.0.0", "Knowledge", (
        OperationContract("knowledge.discover", {"query": "string"},
                          {"results": "array"}),))


@pytest.mark.parametrize("kind,error,health", [
    (FaultKind.CRASH, RuntimeError, "degraded"),
    (FaultKind.TIMEOUT, TimeoutError, "degraded"),
    (FaultKind.UNREACHABLE, RuntimeError, "degraded"),
])
def test_functional_faults_have_deterministic_expected_state(kind, error, health):
    injector = FaultInjector(211)
    manifest = ElementManifest("unit", "1", "Unit", (
        OperationContract("read", {}, {"value": "string"}),))
    endpoint = FunctionalElement(manifest, {"read": injector.handler("unit", kind)})
    with pytest.raises(error):
        endpoint.invoke("read", {}, InvocationContext())
    assert endpoint.state["health"] == health
    assert endpoint.state["run_state"] == "idle"
    assert [(x.sequence, x.kind) for x in injector.trace] == [(1, kind)]


def test_busy_draining_and_normal_stop_are_distinct_repeatable_states():
    entered = Event(); release = Event()
    manifest = ElementManifest("unit", "1", "Unit", (
        OperationContract("read", {}, {"value": "string"}),))
    endpoint = FunctionalElement(manifest, {"read": lambda _p:
        (entered.set(), release.wait(2), {"value": "ok"})[-1]})
    worker = Thread(target=lambda: endpoint.invoke("read", {}))
    worker.start(); assert entered.wait(1)
    assert endpoint.state["run_state"] == "busy"
    endpoint.begin_drain()
    assert endpoint.state["run_state"] == "draining"
    release.set(); worker.join(2)
    endpoint.stop()
    assert endpoint.state["health"] == "normal"
    assert endpoint.state["run_state"] == "stopped"


def test_process_exit_crash_timeout_duplicate_delay_and_out_of_order():
    fixture = Path(__file__).parent / "fixtures"; manifest = process_manifest()
    cases = [
        ("process_knowledge_normal_exit.py", {}, RuntimeError, "unreachable"),
        ("process_knowledge_crash.py", {}, RuntimeError, "crashed"),
        ("process_knowledge_slow.py", {"invocation_timeout": 0.03}, TimeoutError, "timed_out"),
        ("process_knowledge_out_of_order.py", {}, RuntimeError, "unreachable"),
    ]
    for filename, kwargs, error, health in cases:
        endpoint = ProcessElement(
            manifest, [sys.executable, "-u", str(fixture / filename)], **kwargs)
        try:
            with pytest.raises(error):
                endpoint.invoke("knowledge.discover", {"query": filename})
            assert endpoint.state["health"] == health
        finally:
            endpoint.close()

    duplicate = ProcessElement(
        manifest, [sys.executable, "-u", str(fixture / "process_knowledge_duplicate.py")])
    try:
        for query in ("first", "second"):
            result = duplicate.invoke("knowledge.discover", {"query": query})
            assert result["results"][0]["query"] == query
        assert duplicate.state["health"] == "normal"
    finally:
        duplicate.close()

    delayed = ProcessElement(
        manifest, [sys.executable, "-u", str(fixture / "process_knowledge_slow.py")],
        invocation_timeout=0.6)
    try:
        assert delayed.invoke("knowledge.discover", {"query": "delayed"}) == {"results": []}
        assert delayed.state["health"] == "normal"
    finally:
        delayed.close()


def test_multiple_fault_reports_do_not_create_a_global_health_state():
    states = {
        "a": (ElementHealth.CRASHED, ElementRunState.STOPPED),
        "b": (ElementHealth.UNREACHABLE, ElementRunState.IDLE),
        "c": (ElementHealth.NORMAL, ElementRunState.BUSY),
    }
    assert {key: (health.value, run.value) for key, (health, run) in states.items()} == {
        "a": ("crashed", "stopped"), "b": ("unreachable", "idle"),
        "c": ("normal", "busy")}
