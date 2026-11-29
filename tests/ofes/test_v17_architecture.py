import pytest

from weavien.ofes import (
    CompositionExecutionError, ElementManifest, FunctionalElement,
    OFESCoordinator, OperationContract, RelationSpec,
)
from weavien.ofes.workbench import build_deterministic_workbench


def test_relation_authorization_pause_resume_and_revision():
    left = ElementManifest("left", "1", "Left", (
        OperationContract("left.run", {"value": "string"}, {"value": "string"}),))
    right = ElementManifest("right", "1", "Right", (
        OperationContract("right.run", {"value": "string"}, {"done": "string"}),))
    coordinator = OFESCoordinator()
    coordinator.register(left)
    coordinator.register(right)
    relation = coordinator.propose_relation(RelationSpec(
        "left", "left.run", "right", "right.run", (("value", "value"),)))
    assert coordinator.compatible_targets("left", "left.run") == ({
        "element_id": "right", "operation_id": "right.run",
        "field_map": (("value", "value"),),
    },)
    with pytest.raises(PermissionError):
        coordinator.activate_relation(relation.id, authorized=False)
    coordinator.validate_relation(relation.id, actor="tester")
    authorized = coordinator.authorize_relation(relation.id, authorized_by="tester")
    assert authorized.state.value == "authorized"
    active = coordinator.activate_relation(relation.id, authorized=True)
    coordinator.suspend_relation(active.id)
    with pytest.raises(PermissionError):
        coordinator.resume_relation(active.id, authorized=False)
    assert coordinator.resume_relation(active.id, authorized=True).state.value == "active"
    assert coordinator.revision > 1


def test_element_lifecycle_permissions_and_state():
    manifest = ElementManifest("secure", "1", "Secure", (
        OperationContract("secure.run", {}, {"ok": "boolean"}, ("execute",)),))
    element = FunctionalElement(manifest, {"secure.run": lambda _p: {"ok": True}})
    with pytest.raises(PermissionError):
        element.invoke("secure.run", {})
    element.pause()
    with pytest.raises(RuntimeError, match="element_not_active"):
        element.invoke("secure.run", {})
    element.resume()
    from weavien.ofes import InvocationContext
    assert element.invoke("secure.run", {}, InvocationContext(frozenset({"execute"}))) == {"ok": True}
    assert element.state["invocation_count"] == 1


def test_execution_error_contains_partial_trace():
    service = build_deterministic_workbench()
    service.endpoints.detach("unit.analysis")
    with pytest.raises(CompositionExecutionError) as caught:
        service.engine.execute(service.operations, {"unit.knowledge": {"topic": "OFES"}})
    trace = caught.value.execution.to_dict()
    assert trace["executions"][0]["element_id"] == "unit.knowledge"
    assert trace["error"]["element_id"] == "unit.analysis"


def test_nested_composition_external_detach_keeps_internal_graph():
    service = build_deterministic_workbench()
    internal_relations = tuple(r.id for r in service.coordinator.relations())
    state = service.action("wrap_composition")
    assert state["nested_composition"]["members"] == [
        "unit.knowledge", "unit.analysis", "unit.summary"]
    result = service.nested.invoke("research.run", {"topic": "OFES"})
    assert result["summary"].startswith("Summary: Deterministic")
    unauthorized = service.action("connect_external", {"authorized": False})
    assert unauthorized["error"]["type"] == "PermissionError"
    connected = service.action("connect_external", {"authorized": True})
    assert connected["nested_composition"]["external_relations"][0]["state"] == "active"
    disconnected = service.action("disconnect_external")
    assert disconnected["nested_composition"]["external_relations"][0]["state"] == "dissolved"
    assert tuple(r.id for r in service.coordinator.relations()) == internal_relations
    assert service.nested.invoke("research.run", {"topic": "still works"})["summary"]


def test_presentation_tracks_execution_and_relation_changes():
    service = build_deterministic_workbench()
    initial = service.present()
    assert initial["contract_version"] == "ofes.presentation/1.0"
    assert initial["can_execute"] and len(initial["active_units"]) == 3
    executed = service.action("execute", {"topic": "relationships"})
    assert executed["execution"]["order"] == [
        "unit.knowledge", "unit.analysis", "unit.summary"]
    assert executed["execution"]["outputs"]["unit.summary"]["summary"].startswith("Summary:")
    first = next(r for r in executed["relations"] if r["source"] == "unit.knowledge")
    suspended = service.action("suspend_relation", {"relation_id": first["id"]})
    assert not suspended["can_execute"]
    resumed = service.action("resume_relation", {"relation_id": first["id"], "authorized": True})
    assert resumed["can_execute"]
