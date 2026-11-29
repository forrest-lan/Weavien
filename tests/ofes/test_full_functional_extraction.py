from types import SimpleNamespace

import pytest

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.ofes import (
    ElementManifest, ElementRegistry, FunctionalElement, IntentCompositionService,
    IntentRequest, LocalEndpointDirectory, OFESCoordinator, OperationContract,
    RelationSpec, RelationState,
)
from weavien.ofes.plugin_adapters import plugin_runtime_element


def element(element_id, operation_id, inputs, outputs, handler, **metadata):
    manifest = ElementManifest(
        element_id, "1.0.0", element_id,
        (OperationContract(operation_id, inputs, outputs),),
        **metadata,
    )
    return FunctionalElement(manifest, {operation_id: handler})


def test_full_manifest_declares_autonomy_boundary_and_serializes_side_effects():
    unit = element(
        "editor", "editor.read", {"document_id": "string"}, {"text": "string"},
        lambda payload: {"text": payload["document_id"]},
        ownership="DocumentAPI/EditorBridge", dependencies=("workspace",),
        state_contract={"authority": "CodeMirror6"}, presentation={"surface": "editor"},
        concurrency="serialized", primitive_type="editor-adapter",
    )
    assert unit.manifest.ownership == "DocumentAPI/EditorBridge"
    assert unit.manifest.dependencies == ("workspace",)
    assert unit.state["concurrency"] == "serialized"


def test_modern_relation_lifecycle_is_historical_isolated_and_idempotent():
    source = element("source", "read", {"topic": "string"}, {"text": "string"},
                     lambda payload: {"text": payload["topic"]})
    target = element("target", "write", {"text": "string"}, {"saved": "boolean"},
                     lambda _payload: {"saved": True})
    coordinator = OFESCoordinator()
    for unit in (source, target):
        coordinator.register(unit.manifest)
    proposed = coordinator.propose_relation(RelationSpec(
        "source", "read", "target", "write", (("text", "text"),),
        permissions=("document.write",), composition_id="composition-a",
    ))
    assert coordinator.validate_relation(proposed.id, actor="user").state == RelationState.VALIDATING
    with pytest.raises(PermissionError):
        coordinator.authorize_relation(proposed.id, authorized_by="user")
    coordinator.authorize_relation(
        proposed.id, authorized_by="user", permissions=("document.write",))
    coordinator.activate_relation(proposed.id, authorized=True)
    context = coordinator.begin_invocation(proposed.id)
    context.session_state["draft"] = "temporary"
    coordinator.end_invocation(proposed.id)
    coordinator.preserve_artifact(proposed.id, {"path": "result.md"})
    assert coordinator.pause_relation(proposed.id).state == RelationState.PAUSED
    assert coordinator.resume_relation(proposed.id, authorized=True).state == RelationState.ACTIVE
    released = coordinator.release_relation(proposed.id, actor="user")
    assert released.state == RelationState.DECOUPLED
    assert coordinator.release_relation(proposed.id, actor="user") is released
    assert released.artifacts == ({"path": "result.md"},)
    assert [event.state for event in coordinator.relation_history(proposed.id)] == [
        RelationState.PROPOSED, RelationState.VALIDATING, RelationState.AUTHORIZED,
        RelationState.ACTIVE, RelationState.PAUSED, RelationState.VALIDATING,
        RelationState.AUTHORIZED, RelationState.ACTIVE, RelationState.RELEASING, RelationState.DECOUPLED,
    ]
    with pytest.raises(KeyError):
        coordinator.coupling_context(proposed.id)


def test_one_element_participates_in_two_compositions_with_private_contexts():
    editor = element("editor", "read", {"document_id": "string"}, {"text": "string"},
                     lambda payload: {"text": payload["document_id"]})
    left = element("left", "consume", {"text": "string"}, {"value": "string"},
                   lambda payload: {"value": payload["text"]})
    right = element("right", "consume", {"text": "string"}, {"value": "string"},
                    lambda payload: {"value": payload["text"]})
    registry, coordinator = ElementRegistry(), OFESCoordinator()
    for unit in (editor, left, right):
        registry.register(unit)
        coordinator.register(unit.manifest)
    ids = []
    for target, composition_id in (("left", "a"), ("right", "b")):
        relation = coordinator.propose_relation(RelationSpec(
            "editor", "read", target, "consume", (("text", "text"),),
            composition_id=composition_id,
        ))
        coordinator.establish_relation(relation.id, authorized_by="test-user")
        ids.append(relation.id)
    first, second = (coordinator.coupling_context(item) for item in ids)
    first.session_state["selection"] = 1
    assert second.session_state == {}
    assert registry.get("editor") is editor
    coordinator.release_relation(ids[0])
    assert coordinator.relations()[0].id == ids[1]


def test_failed_relation_recovers_paused_before_fresh_authorization_and_activation():
    source = element("source", "read", {}, {"text": "string"}, lambda _payload: {"text": "ok"})
    target = element("target", "use", {"text": "string"}, {"done": "boolean"},
                     lambda _payload: {"done": True})
    coordinator = OFESCoordinator()
    coordinator.register(source.manifest); coordinator.register(target.manifest)
    relation = coordinator.propose_relation(RelationSpec(
        "source", "read", "target", "use", (("text", "text"),)))
    coordinator.establish_relation(relation.id, authorized_by="test-user")
    assert coordinator.fail_relation(relation.id, "worker-crashed").state == RelationState.FAILED
    with pytest.raises(PermissionError):
        coordinator.recover_relation(relation.id, authorized=False)
    assert coordinator.recover_relation(relation.id, authorized=True).state == RelationState.PAUSED
    with pytest.raises(PermissionError, match="fresh_authorization"):
        coordinator.resume_relation(relation.id, authorized=True)
    assert coordinator.reauthorize_relation(
        relation.id, authorized_by="new-user", permissions=()).state == RelationState.AUTHORIZED
    assert coordinator.activate_relation(
        relation.id, authorized=True).state == RelationState.ACTIVE


class FakePluginRuntime:
    def __init__(self, manifest):
        self.manifest = manifest
        self.calls = []

    def state(self, _plugin_id):
        return "running"

    def status(self, plugin_id):
        return {"id": plugin_id, "state": "running"}

    def run_command(self, command_id, *args, **kwargs):
        self.calls.append((command_id, args, kwargs))
        return {"ok": True}

    def contribution(self, kind, contribution_id):
        return {"kind": kind, "id": contribution_id, "handler": lambda: None}


def test_plugin_adapter_uses_existing_runtime_and_handles_duplicate_contribution_names():
    manifest = PluginManifest(
        "sample", "1.0", "Sample", type=PluginType.SERVICE,
        contributes=PluginContributions(
            commands=("document.import",), integrations=("document.import",)),
        permissions=("command.register", "integration.register"),
    )
    runtime = FakePluginRuntime(manifest)
    adapter = plugin_runtime_element(runtime, manifest)
    result = adapter.invoke(
        "plugin.command.invoke",
        {"command_id": "document.import", "arguments": {"__args__": ["a.docx"]}},
        SimpleNamespace(permissions=frozenset(manifest.permissions)),
    )
    assert result == {"result": {"ok": True}}
    assert runtime.calls == [("document.import", ("a.docx",), {})]
    assert len(adapter.manifest.resources) == 2


def test_intent_plan_is_contract_validated_then_saved_after_authorized_activation():
    source = element("knowledge", "knowledge.search", {"topic": "string"}, {"text": "string"},
                     lambda payload: {"text": "source:" + payload["topic"]},
                     capabilities=("knowledge.search",))
    summary = element("summary", "summary.create", {"text": "string"}, {"markdown": "string"},
                      lambda payload: {"markdown": "# " + payload["text"]},
                      capabilities=("document.summarize",))
    registry, coordinator, endpoints = ElementRegistry(), OFESCoordinator(), LocalEndpointDirectory()
    for unit in (source, summary):
        registry.register(unit); coordinator.register(unit.manifest); endpoints.attach(unit)
    runtime = SimpleNamespace(registry=registry, coordinator=coordinator, endpoints=endpoints)
    service = IntentCompositionService(runtime)
    plan = service.propose(IntentRequest(
        "search knowledge and summarize", {"topic": "string"}, {"markdown": "string"},
        required_capabilities=("knowledge.search", "document.summarize"),
    ))
    composition = service.activate(plan, authorized_by="user")
    assert composition.invoke({"topic": "OFES"}) == {"markdown": "# source:OFES"}
    assert service.saved_plans() == (plan,)
