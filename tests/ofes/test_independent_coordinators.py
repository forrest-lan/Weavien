from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.coordinator import OFESCoordinator, RelationSpec


def test_two_coordinators_organize_same_capabilities_independently():
    knowledge = ElementManifest(
        id="weavien.knowledge", version="1.0.0", name="Knowledge",
        operations=(OperationContract(id="knowledge.discover",
            inputs={"query": "string"}, outputs={"results": "array"}),),
    )
    ai = ElementManifest(
        id="weavien.ai", version="1.0.0", name="AI",
        operations=(OperationContract(id="ai.summarize",
            inputs={"sources": "array"}, outputs={"summary": "string"}),),
    )
    left = OFESCoordinator()
    right = OFESCoordinator()
    for coordinator in (left, right):
        coordinator.register(knowledge)
        coordinator.register(ai)

    spec = RelationSpec(
        "weavien.knowledge", "knowledge.discover",
        "weavien.ai", "ai.summarize",
        (("sources", "results"),), purpose="research-brief",
    )
    left_relation = left.propose_relation(spec, created_by="workspace-A")
    right_relation = right.propose_relation(spec, created_by="workspace-B")
    left.establish_relation(left_relation.id, authorized_by="test-user")
    right.establish_relation(right_relation.id, authorized_by="test-user")

    assert left.relations()[0].state.value == "active"
    assert right.relations()[0].state.value == "active"
    left.dissolve_relation(left_relation.id)
    assert left.relations() == ()
    assert right.relations()[0].state.value == "active"
    # Both coordinators can independently discover the same published capabilities.
    assert {item["element_id"] for item in left.discover()} == {"weavien.knowledge", "weavien.ai"}
    assert {item["element_id"] for item in right.discover()} == {"weavien.knowledge", "weavien.ai"}


def test_coordinator_can_suspend_a_relation_without_affecting_another():
    manifest = ElementManifest(
        id="unit.echo", version="1.0.0", name="Echo",
        operations=(OperationContract(id="echo.run", inputs={"text": "string"},
                                      outputs={"text": "string"}),),
    )
    first, second = OFESCoordinator(), OFESCoordinator()
    first.register(manifest)
    second.register(manifest)
    spec = RelationSpec("unit.echo", "echo.run", "unit.echo", "echo.run",
                        (("text", "text"),))
    a = first.propose_relation(spec)
    b = second.propose_relation(spec)
    first.establish_relation(a.id, authorized_by="test-user")
    second.establish_relation(b.id, authorized_by="test-user")
    first.suspend_relation(a.id)
    assert first.relations()[0].state.value == "suspended"
    assert second.relations()[0].state.value == "active"
