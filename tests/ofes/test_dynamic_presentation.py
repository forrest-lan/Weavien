import pytest
from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.presentation import (
    DynamicUIRenderer, InputField, OutputView, PresentationManifest,
)


def knowledge():
    return ElementManifest(
        id="weavien.knowledge", version="1.0.0", name="Knowledge",
        operations=(OperationContract(
            id="knowledge.discover",
            inputs={"query": "string", "limit": "integer"},
            outputs={"results": "array"},
        ),),
    )


def test_manifest_generates_safe_declarative_search_panel():
    manifest = knowledge()
    presentation = PresentationManifest(
        element_id=manifest.id, title="知识发现", operation_id="knowledge.discover",
        description="搜索当前工作空间的研究资料",
        inputs=(InputField("query", "研究主题", "string", placeholder="输入主题"),
                InputField("limit", "结果数量", "integer", control="number")),
        outputs=(OutputView("results", "相关资料", "array", "source-list"),),
    )
    tree = DynamicUIRenderer().render_element(manifest, presentation)
    assert tree["kind"] == "element"
    assert tree["inputs"][0]["type"] == "text"
    assert tree["outputs"][0]["type"] == "source-list"


def test_relationship_changes_generated_workspace_without_rewriting_unit_ui():
    knowledge_manifest = knowledge()
    ai_manifest = ElementManifest(
        id="weavien.ai", version="1.0.0", name="AI",
        operations=(OperationContract(id="ai.summarize", inputs={"content": "string"},
                                      outputs={"summary": "string"}),),
    )
    knowledge_ui = PresentationManifest(
        element_id=knowledge_manifest.id, title="知识发现", operation_id="knowledge.discover",
        inputs=(InputField("query", "主题", "string"), InputField("limit", "数量", "integer")),
        outputs=(OutputView("results", "资料", "array", "source-list"),),
    )
    ai_ui = PresentationManifest(
        element_id=ai_manifest.id, title="观点提炼", operation_id="ai.summarize",
        inputs=(InputField("content", "待分析内容", "string", control="textarea"),),
        outputs=(OutputView("summary", "摘要", "string", "markdown"),),
    )
    renderer = DynamicUIRenderer()
    manifests = {knowledge_manifest.id: knowledge_manifest, ai_manifest.id: ai_manifest}
    presentations = {knowledge_manifest.id: knowledge_ui, ai_manifest.id: ai_ui}
    first = renderer.render_relationship(manifests, presentations, {knowledge_manifest.id})
    second = renderer.render_relationship(manifests, presentations,
                                          {knowledge_manifest.id, ai_manifest.id})
    third = renderer.render_relationship(manifests, presentations, {ai_manifest.id})
    assert [node["element_id"] for node in first["children"]] == ["weavien.knowledge"]
    assert len(second["children"]) == 2
    assert [node["element_id"] for node in third["children"]] == ["weavien.ai"]
    assert knowledge_ui.title == "知识发现"  # unit's own presentation is unchanged


def test_presentation_cannot_inject_executable_markup_or_mismatch_contract():
    manifest = knowledge()
    with pytest.raises(ValueError, match="presentation_control_not_allowed"):
        InputField("query", "主题", "string", control="javascript")
    bad = PresentationManifest(
        element_id=manifest.id, title="伪装", operation_id="knowledge.discover",
        inputs=(InputField("query", "主题", "integer", control="number"),),
    )
    with pytest.raises(ValueError, match="presentation_input_contract_mismatch"):
        DynamicUIRenderer().render_element(manifest, bad)


def test_presentation_rejects_identity_mismatch_and_unsupported_layout():
    manifest = knowledge()
    wrong_identity = PresentationManifest("other", "x", "knowledge.discover")
    with pytest.raises(ValueError, match="presentation_element_identity_mismatch"):
        wrong_identity.validate_against(manifest)
    bad_layout = PresentationManifest(manifest.id, "x", "knowledge.discover", layout="raw-html")
    with pytest.raises(ValueError, match="presentation_layout_not_allowed"):
        DynamicUIRenderer().render_element(manifest, bad_layout)
