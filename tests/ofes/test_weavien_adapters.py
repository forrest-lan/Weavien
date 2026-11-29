import pytest

from weavien.ofes.contracts import InvocationContext
from weavien.ofes.weavien_adapters import build_weavien_ofes_runtime


class FakeSnapshot:
    text = "# Hello\nA useful document."
    revision = 7
    path = "source.md"


class FakeWorkspace:
    def snapshot(self, document_id):
        assert document_id == "doc-1"
        return FakeSnapshot()


class FakeAI:
    def __init__(self):
        self.prompts = []

    def complete(self, prompt, *, system=None):
        self.prompts.append((prompt, system))
        return {"ok": True, "text": "A concise summary."}


class FakeFileService:
    def __init__(self):
        self.writes = []

    def save_markdown(self, path, content):
        self.writes.append((path, content))
        return {"ok": True, "path": path}


def test_real_service_adapters_compose_and_dissolve_without_destroying_units():
    ai = FakeAI()
    files = FakeFileService()
    runtime = build_weavien_ofes_runtime(FakeWorkspace(), ai, files)

    assert {item["element_id"] for item in runtime.coordinator.discover()} == {
        "weavien.document", "weavien.ai", "weavien.storage"
    }

    composition = runtime.create_summary_composition(authorized=True)
    result = composition.invoke(
        "doc-1", "summary.md", permissions=frozenset({"workspace.write"})
    )

    assert result == {"saved": True, "path": "summary.md"}
    assert files.writes == [("summary.md", "A concise summary.")]
    assert "A useful document." in ai.prompts[0][0]

    composition.dissolve()
    with pytest.raises(RuntimeError, match="composition_relation_inactive"):
        composition.invoke("doc-1", "after-dissolve.md", permissions=frozenset({"workspace.write"}))
    assert len(composition.composition.last_trace["completed_steps"]) == 3
    assert runtime.document.invoke("document.read", {"document_id": "doc-1"})["revision"] == 7
    assert runtime.ai.invoke("ai.summarize", {"content": "independent call"})["summary"] == "A concise summary."
    assert runtime.storage.invoke(
        "storage.write_markdown", {"path": "other.md", "content": "x"},
        InvocationContext(permissions=frozenset({"workspace.write"}))
    )["saved"] is True


def test_storage_adapter_requires_explicit_permission():
    runtime = build_weavien_ofes_runtime(FakeWorkspace(), FakeAI(), FakeFileService())
    with pytest.raises(PermissionError, match="permission_required"):
        runtime.storage.invoke(
            "storage.write_markdown", {"path": "summary.md", "content": "x"}
        )


def test_composition_does_not_write_without_storage_permission():
    runtime = build_weavien_ofes_runtime(FakeWorkspace(), FakeAI(), FakeFileService())
    composition = runtime.create_summary_composition(authorized=True)
    with pytest.raises(PermissionError, match="permission_required"):
        composition.invoke("doc-1", "summary.md")


def test_composition_relationship_requires_authorization_and_rolls_back():
    runtime = build_weavien_ofes_runtime(FakeWorkspace(), FakeAI(), FakeFileService())
    with pytest.raises(PermissionError, match="relation_activation_requires_authorization"):
        runtime.create_summary_composition()
    assert runtime.registry.relations == ()
    assert all(item.state.value == "dissolved"
               for item in runtime.coordinator.relations(include_dissolved=True))
    assert runtime.document.invoke("document.read", {"document_id": "doc-1"})["revision"] == 7


def test_adapters_use_real_document_workspace_ai_service_and_host_file_service(tmp_path):
    from services.ai.model_service import AIService
    from runtime.files import FileSystemService
    from weavien.core.workspace import DocumentWorkspace

    class StubProvider:
        loaded = False

        def health(self):
            return {"ok": True}

        def shutdown(self):
            return None

        def chat(self, messages, **kwargs):
            assert any("A real workspace document" in item["content"] for item in messages)
            return "摘要：真实文档内容。"

    workspace = DocumentWorkspace(text="# 标题\n\nA real workspace document.")
    ai_service = AIService()
    ai_service.provider = StubProvider()
    file_service = FileSystemService()

    runtime = build_weavien_ofes_runtime(workspace, ai_service, file_service, workspace_root=str(tmp_path))
    composition = runtime.create_summary_composition(authorized=True)
    output = tmp_path / "summary.md"

    result = composition.invoke(
        "main", str(output), permissions=frozenset({"workspace.write"})
    )

    assert result["saved"] is True
    assert output.read_text(encoding="utf-8") == "摘要：真实文档内容。"
    composition.dissolve()
    assert runtime.document.invoke("document.read", {"document_id": "main"})["revision"] == 0
    ai_service.shutdown()


def test_storage_adapter_rejects_paths_outside_configured_workspace(tmp_path):
    runtime = build_weavien_ofes_runtime(
        FakeWorkspace(), FakeAI(), FakeFileService(), workspace_root=str(tmp_path / "workspace")
    )
    composition = runtime.create_summary_composition(authorized=True)
    with pytest.raises(PermissionError, match="workspace_path_outside_root"):
        composition.invoke(
            "doc-1", str(tmp_path / "outside.md"),
            permissions=frozenset({"workspace.write"})
        )



def test_endpoint_detach_suspends_relationship_without_destroying_element():
    runtime = build_weavien_ofes_runtime(FakeWorkspace(), FakeAI(), FakeFileService())
    composition = runtime.create_summary_composition(authorized=True)
    detached = runtime.detach_element("weavien.ai")
    assert detached is runtime.ai
    assert all(item.state.value == "suspended" for item in runtime.coordinator.relations())
    with pytest.raises(RuntimeError, match="composition_relation_inactive"):
        composition.invoke("doc-1", "summary.md", permissions=frozenset({"workspace.write"}))
    assert detached.invoke("ai.summarize", {"content": "still autonomous"})["summary"] == "A concise summary."


def test_composition_records_completed_steps_and_failure_trace():
    class FailingAI(FakeAI):
        def complete(self, prompt, *, system=None):
            raise RuntimeError("provider_offline")
    runtime = build_weavien_ofes_runtime(FakeWorkspace(), FailingAI(), FakeFileService())
    composition = runtime.create_summary_composition(authorized=True)
    with pytest.raises(RuntimeError, match="provider_offline") as caught:
        composition.invoke("doc-1", "summary.md", permissions=frozenset({"workspace.write"}))
    trace = caught.value.execution_trace
    assert len(trace["completed_steps"]) == 1
    assert trace["failed_step"]["element_id"] == "weavien.ai"
    assert trace["failed_step"]["error"] == "provider_offline"


def test_daily_templates_and_knowledge_are_independent_registered_elements(tmp_path):
    from runtime.daily_templates import DailyTemplateService

    class FakeKnowledge:
        def retrieve(self, mode, query, *, limit=6):
            assert mode == "mixed"
            assert query == "原子自组织"
            return [{
                "title": "研究笔记", "path": "/workspace/research.md",
                "snippet": "功能单元通过关系形成整体。", "sourceKind": "note",
            }]

    resource = tmp_path / "resources" / "templates" / "daily"
    resource.mkdir(parents=True)
    (resource / "default.md").write_text("# 默认模板\\n\\n## 今日方向", encoding="utf-8")
    templates = DailyTemplateService(tmp_path / "resources", tmp_path / "user")
    runtime = build_weavien_ofes_runtime(
        FakeWorkspace(), FakeAI(), FakeFileService(),
        daily_template_service=templates, knowledge_service=FakeKnowledge(),
    )

    discovered = {item["element_id"] for item in runtime.coordinator.discover()}
    assert "weavien.daily_templates" in discovered
    assert "weavien.knowledge" in discovered

    template = runtime.daily_templates.invoke(
        "daily_templates.read", {"template_id": "daily.default"}
    )
    assert template["content"].startswith("# 默认模板")
    assert template["builtin"] is True

    found = runtime.knowledge.invoke(
        "knowledge.discover", {"query": "原子自组织", "limit": 5}
    )
    assert found["results"][0]["path"] == "/workspace/research.md"
    assert "功能单元" in found["results"][0]["snippet"]

    # Both units remain independently callable; discovery does not write or edit source files.
    assert runtime.daily_templates.invoke("daily_templates.list", {})["templates"]
    assert runtime.knowledge.invoke("knowledge.discover", {"query": "", "limit": 5}) == {"results": []}
    assert (resource / "default.md").read_text(encoding="utf-8").startswith("# 默认模板")


def test_knowledge_template_ai_composition_and_dissolution_keep_units_autonomous(tmp_path):
    from runtime.daily_templates import DailyTemplateService

    class FakeKnowledge:
        def retrieve(self, mode, query, *, limit=6):
            return [{"title": "原子自组织研究", "path": "/notes/atoms.md",
                     "snippet": "简单单元通过关系形成更高层次结构。", "sourceKind": "note"}]

    resource = tmp_path / "resources" / "templates" / "daily"
    resource.mkdir(parents=True)
    (resource / "research.md").write_text("# 研究模板\\n\\n## 今日问题\\n## 资料观点\\n## 下一步", encoding="utf-8")
    templates = DailyTemplateService(tmp_path / "resources", tmp_path / "user")
    ai = FakeAI()
    runtime = build_weavien_ofes_runtime(
        FakeWorkspace(), ai, FakeFileService(),
        daily_template_service=templates, knowledge_service=FakeKnowledge(),
    )

    composition = runtime.create_knowledge_daily_composition(authorized=True)
    result = composition.invoke("原子自组织", "daily.research", limit=4)
    assert result["plan"] == "A concise summary."
    assert result["sources"][0]["path"] == "/notes/atoms.md"
    assert "研究模板" in ai.prompts[-1][0]
    assert "简单单元通过关系形成" in ai.prompts[-1][0]

    composition.dissolve()
    assert runtime.knowledge.invoke(
        "knowledge.discover", {"query": "原子自组织", "limit": 4}
    )["results"][0]["path"] == "/notes/atoms.md"
    assert runtime.daily_templates.invoke(
        "daily_templates.read", {"template_id": "daily.research"}
    )["builtin"] is True
    assert runtime.ai.invoke(
        "ai.summarize", {"content": "独立运行"}
    )["summary"] == "A concise summary."
    with pytest.raises(RuntimeError, match="composition_relation_inactive"):
        composition.invoke("原子自组织", "daily.research")


def test_knowledge_implementation_can_be_replaced_without_changing_composition(tmp_path):
    from runtime.daily_templates import DailyTemplateService
    from weavien.ofes.element import FunctionalElement
    from weavien.ofes.contracts import ElementManifest, OperationContract

    class OriginalKnowledge:
        def retrieve(self, mode, query, *, limit=6):
            return [{"title": "原知识库", "path": "/old/source.md",
                     "snippet": "旧实现返回的资料", "sourceKind": "note"}]

    class FakeAlternativeKnowledge:
        def __init__(self):
            self.calls = []
        def discover(self, payload):
            self.calls.append(dict(payload))
            return {"results": [{
                "title": "替代知识源", "path": "memory://external/42",
                "snippet": "替代实现通过同一契约返回资料", "sourceKind": "external"
            }]}

    resource = tmp_path / "resources" / "templates" / "daily"
    resource.mkdir(parents=True)
    (resource / "research.md").write_text("# 稳定模板\\n\\n## 今日研究", encoding="utf-8")
    templates = DailyTemplateService(tmp_path / "resources", tmp_path / "user")
    ai = FakeAI()
    runtime = build_weavien_ofes_runtime(
        FakeWorkspace(), ai, FakeFileService(),
        daily_template_service=templates, knowledge_service=OriginalKnowledge(),
    )
    workflow = runtime.create_knowledge_daily_composition(authorized=True)
    before = workflow.invoke("替代知识源测试", "daily.research")
    assert before["sources"][0]["path"] == "/old/source.md"

    alternative = FakeAlternativeKnowledge()
    manifest = ElementManifest(
        id="weavien.knowledge", version="2.0.0", name="Alternative Knowledge Provider",
        operations=(OperationContract(
            id="knowledge.discover",
            inputs={"query": "string", "limit": "integer"},
            outputs={"results": "array"},
        ),),
    )
    replacement = FunctionalElement(manifest, {"knowledge.discover": alternative.discover})
    assert runtime.capabilities.discover("knowledge.discover")[0].provider_id == "weavien.knowledge"
    detached = runtime.replace_element(replacement, authorized=True)
    assert detached is not replacement
    provider = runtime.capabilities.get("weavien.knowledge")
    assert provider.state == "online" and provider.manifest.version == "2.0.0"
    after = workflow.invoke("替代知识源测试", "daily.research")
    assert after["sources"][0]["path"] == "memory://external/42"
    assert "替代实现通过同一契约" in ai.prompts[-1][0]
    assert alternative.calls == [{"query": "替代知识源测试", "limit": 5}]
    assert runtime.daily_templates.invoke(
        "daily_templates.read", {"template_id": "daily.research"}
    )["content"].startswith("# 稳定模板")
    workflow.dissolve()
    assert runtime.knowledge.invoke(
        "knowledge.discover", {"query": "独立调用", "limit": 2}
    )["results"][0]["path"] == "memory://external/42"


def test_knowledge_replacement_rejects_contract_drift_and_requires_authorization(tmp_path):
    from weavien.ofes.element import FunctionalElement
    from weavien.ofes.contracts import ElementManifest, OperationContract

    runtime = build_weavien_ofes_runtime(FakeWorkspace(), FakeAI(), FakeFileService(), knowledge_service=object())
    wrong = FunctionalElement(
        ElementManifest(
            id="weavien.knowledge", version="2.0.0", name="Wrong Contract",
            operations=(OperationContract(
                id="knowledge.discover", inputs={"text": "string"},
                outputs={"items": "array"},
            ),),
        ),
        {"knowledge.discover": lambda payload: {"items": []}},
    )
    with pytest.raises(PermissionError, match="element_replacement_requires_authorization"):
        runtime.replace_element(wrong)
    with pytest.raises(ValueError, match="replacement_contract_incompatible"):
        runtime.replace_element(wrong, authorized=True)


def test_knowledge_daily_composition_uses_independent_process_provider(tmp_path):
    import sys
    from pathlib import Path
    from runtime.daily_templates import DailyTemplateService
    from weavien.ofes.contracts import ElementManifest, OperationContract
    from weavien.ofes.process import ProcessElement

    class OriginalKnowledge:
        def retrieve(self, mode, query, *, limit=6):
            return [{"title": "原始来源", "path": "/local/original.md",
                     "snippet": "本地知识库资料", "sourceKind": "local"}]

    resource = tmp_path / "resources" / "templates" / "daily"
    resource.mkdir(parents=True)
    (resource / "research.md").write_text("# 跨进程模板\\n\\n## 今日研究", encoding="utf-8")
    templates = DailyTemplateService(tmp_path / "resources", tmp_path / "user")
    ai = FakeAI()
    runtime = build_weavien_ofes_runtime(
        FakeWorkspace(), ai, FakeFileService(),
        daily_template_service=templates, knowledge_service=OriginalKnowledge(),
    )
    workflow = runtime.create_knowledge_daily_composition(authorized=True)
    worker = Path(__file__).parent / "fixtures" / "process_knowledge_provider.py"
    manifest = ElementManifest(
        id="weavien.knowledge", version="1.0.0", name="Process Knowledge",
        operations=(OperationContract(
            id="knowledge.discover",
            inputs={"query": "string", "limit": "integer"},
            outputs={"results": "array"},
        ),),
    )
    remote = ProcessElement(manifest, [sys.executable, "-u", str(worker)])
    try:
        runtime.replace_element(remote, authorized=True)
        result = workflow.invoke("跨进程验证", "daily.research")
        assert result["sources"][0]["path"] == "memory://process/research-17"
        assert "独立 Python 进程" in ai.prompts[-1][0]
        assert runtime.daily_templates.invoke(
            "daily_templates.read", {"template_id": "daily.research"}
        )["content"].startswith("# 跨进程模板")
        workflow.dissolve()
        assert remote.invoke(
            "knowledge.discover", {"query": "独立调用", "limit": 2}
        )["results"][0]["sourceKind"] == "process"
    finally:
        remote.close()
