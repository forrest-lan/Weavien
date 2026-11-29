from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.coordinator import OFESCoordinator, RelationSpec
from weavien.ofes.presentation import DynamicUIRenderer, InputField, OutputView, PresentationManifest


def test_composition_ui_is_derived_from_active_relations_and_changes_with_topology():
    knowledge = ElementManifest("unit.knowledge", "1", "Knowledge", (
        OperationContract("knowledge.search", {"query": "string"}, {"sources": "array"}),
    ))
    analysis = ElementManifest("unit.analysis", "1", "Analysis", (
        OperationContract("analysis.summarize", {"sources": "array"}, {"summary": "string"}),
    ))
    summary = ElementManifest("unit.summary", "1", "Summary", (
        OperationContract("summary.format", {"summary": "string"}, {"document": "string"}),
    ))
    manifests = {m.id: m for m in (knowledge, analysis, summary)}
    presentations = {
        "unit.knowledge": PresentationManifest("unit.knowledge", "资料发现", "knowledge.search",
            (InputField("query", "研究主题", "string"),),
            (OutputView("sources", "资料来源", "array", "source-list"),)),
        "unit.analysis": PresentationManifest("unit.analysis", "观点提炼", "analysis.summarize",
            (),
            (OutputView("summary", "观点摘要", "string", "markdown"),)),
        "unit.summary": PresentationManifest("unit.summary", "知识摘要", "summary.format",
            (InputField("summary", "摘要", "string", control="textarea"),),
            (OutputView("document", "摘要文档", "string", "markdown"),)),
    }
    coordinator = OFESCoordinator()
    for manifest in manifests.values():
        coordinator.register(manifest)
    renderer = DynamicUIRenderer()

    first = coordinator.propose_relation(RelationSpec(
        "unit.knowledge", "knowledge.search", "unit.analysis", "analysis.summarize",
        (("sources", "sources"),), purpose="research",
    ))
    coordinator.establish_relation(first.id, authorized_by="test-user")
    view1 = renderer.render_composition(manifests, presentations, coordinator.relations())
    assert {x["element_id"] for x in view1["children"]} == {"unit.knowledge", "unit.analysis"}
    assert len(view1["relations"]) == 1

    second = coordinator.propose_relation(RelationSpec(
        "unit.analysis", "analysis.summarize", "unit.summary", "summary.format",
        (("summary", "summary"),), purpose="knowledge-summary",
    ))
    coordinator.establish_relation(second.id, authorized_by="test-user")
    view2 = renderer.render_composition(manifests, presentations, coordinator.relations())
    assert len(view2["children"]) == 3
    assert len(view2["relations"]) == 2

    coordinator.dissolve_relation(first.id)
    view3 = renderer.render_composition(manifests, presentations, coordinator.relations())
    assert {x["element_id"] for x in view3["children"]} == {"unit.analysis", "unit.summary"}
    assert len(view3["relations"]) == 1


def test_composition_ui_ignores_unrelated_and_suspended_elements():
    manifest = ElementManifest("unit.lonely", "1", "Lonely", (
        OperationContract("lonely.run", {}, {"result": "string"}),
    ))
    presentation = PresentationManifest("unit.lonely", "Lonely", "lonely.run",
        outputs=(OutputView("result", "Result", "string"),))
    renderer = DynamicUIRenderer()
    view = renderer.render_composition({"unit.lonely": manifest},
        {"unit.lonely": presentation}, [])
    assert view == {"kind": "composition", "title": "组合工作台", "children": [], "relations": []}
