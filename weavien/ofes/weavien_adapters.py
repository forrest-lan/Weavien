"""Adapters that expose existing Weavien capabilities as autonomous OFES elements.

The adapters do not reimplement document, AI, or filesystem behavior. They call
the existing Workspace, AIService, and FileSystemService interfaces.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .contracts import ElementManifest, InvocationContext, OperationContract
from .element import FunctionalElement
from .registry import ElementRegistry, CapabilityRegistry
from .coordinator import OFESCoordinator, LocalEndpointDirectory, RelationSpec
from .composition import Composition, CompositionStep
from .platform_element import PlatformElement


def document_element(workspace) -> FunctionalElement:
    def read_document(payload):
        snapshot = workspace.snapshot(payload["document_id"])
        return {
            "content": snapshot.text,
            "revision": snapshot.revision,
            "path": snapshot.path or "",
        }

    manifest = ElementManifest(
        id="weavien.document",
        version="1.0.0",
        name="Weavien Document",
        operations=(
            OperationContract(
                id="document.read",
                inputs={"document_id": "string"},
                outputs={"content": "string", "revision": "integer", "path": "string"},
            ),
        ),
    )
    return FunctionalElement(manifest, {"document.read": read_document})


def ai_element(ai_service) -> FunctionalElement:
    def complete_operation(payload, instruction, output_key):
        result = ai_service.complete(
            str(payload["content"]),
            system=instruction,
        )
        if not isinstance(result, dict) or not result.get("ok"):
            raise RuntimeError(str((result or {}).get("error") or f"{output_key}_failed"))
        text = str(result.get("text") or "").strip()
        if not text:
            raise RuntimeError(f"{output_key}_empty")
        return {output_key: text}

    def generate(payload):
        return complete_operation(payload, "Follow the user's instruction. Do not invent facts.", "text")

    def rewrite(payload):
        return complete_operation(payload, "Rewrite while preserving meaning and factual claims.", "text")

    def analyse(payload):
        return complete_operation(payload, "Separate source facts, inferences, risks, and open questions.", "analysis")

    def continue_text(payload):
        return complete_operation(payload, "Continue naturally from the supplied text without repeating it.", "continuation")

    def summarize(payload):
        prompt = (
            "请对以下文档进行忠实摘要。保留核心观点、关键事实和必要的结构；"
            "不要添加原文没有的信息。只输出摘要正文。\n\n"
            f"文档内容：\n{payload['content']}"
        )
        result = ai_service.complete(
            prompt,
            system="你是严谨的文档摘要助手。不得编造事实。",
        )
        if not isinstance(result, dict) or not result.get("ok"):
            raise RuntimeError("ai_summarization_failed")
        summary = str(result.get("text") or "").strip()
        if not summary:
            raise RuntimeError("ai_summarization_empty")
        return {"summary": summary}

    def create_daily_plan(payload):
        sources = payload["sources"]
        template = payload["template"]
        source_text = "\\n\\n".join(
            f"[来源：{item.get('title') or '未命名'} | {item.get('path') or '路径未知'}]\\n{item.get('snippet') or ''}"
            for item in sources
        ) or "没有检索到相关资料。请明确说明这一点，不要编造来源。"
        prompt = (
            "请根据用户研究方向、检索到的资料和每日工作模板，生成一份可执行的今日工作安排。"
            "优先使用模板结构；区分来源事实与建议；每个资料观点保留来源标题和路径；"
            "没有证据的内容标注为建议，不得伪造引用。只输出 Markdown。\\n\\n"
            f"研究方向：{payload['query']}\\n\\n"
            f"模板：\\n{template}\\n\\n"
            f"检索资料：\\n{source_text}"
        )
        result = ai_service.complete(prompt, system="你是严谨的个人研究与工作规划助手。事实、推断和建议必须区分。")
        if not isinstance(result, dict) or not result.get("ok"):
            raise RuntimeError("daily_plan_generation_failed")
        plan = str(result.get("text") or "").strip()
        if not plan:
            raise RuntimeError("daily_plan_generation_empty")
        return {"plan": plan, "sources": sources}

    manifest = ElementManifest(
        id="weavien.ai",
        version="1.1.0",
        name="Weavien AI",
        operations=(
            OperationContract(id="ai.generate", inputs={"content": "string"}, outputs={"text": "string"}),
            OperationContract(id="ai.rewrite", inputs={"content": "string"}, outputs={"text": "string"}),
            OperationContract(id="ai.analyse", inputs={"content": "string"}, outputs={"analysis": "string"}),
            OperationContract(id="ai.continue", inputs={"content": "string"}, outputs={"continuation": "string"}),
            OperationContract(id="ai.summarize", inputs={"content": "string"}, outputs={"summary": "string"}),
            OperationContract(id="ai.create_daily_plan",
                inputs={"query": "string", "sources": "array", "template": "string"},
                outputs={"plan": "string", "sources": "array"}),
        ),
    )
    return FunctionalElement(manifest, {
        "ai.generate": generate, "ai.rewrite": rewrite, "ai.analyse": analyse,
        "ai.continue": continue_text, "ai.summarize": summarize,
        "ai.create_daily_plan": create_daily_plan,
    }, provider={"authority": "AIService", "instance": id(ai_service)})


def _workspace_root(workspace_root) -> Path | None:
    value = workspace_root() if callable(workspace_root) else workspace_root
    return Path(value).expanduser().resolve() if value else None


def workspace_target(workspace_root, requested_path: str) -> tuple[Path, Path]:
    root = _workspace_root(workspace_root)
    if root is None:
        raise RuntimeError("workspace_scope_unavailable")
    requested = Path(requested_path).expanduser()
    target = (requested if requested.is_absolute() else root / requested).resolve()
    if target == root:
        raise PermissionError("workspace_root_is_not_a_file")
    if root not in target.parents:
        raise PermissionError("workspace_path_outside_root")
    if not root.is_dir():
        raise RuntimeError("workspace_scope_unavailable")
    return root, target


def storage_element(file_service, workspace_root=None) -> FunctionalElement:

    def write_markdown(payload):
        # Reuse the existing host filesystem service; do not introduce a second
        # path or file-operation implementation. When a workspace root is
        # supplied by the host, constrain output to that workspace.
        if workspace_root is None:
            # Preserve the original adapter contract for callers that did not
            # configure a workspace boundary. The desktop workbench always
            # supplies its live workspace provider and takes the validated path.
            target = payload["path"]
        else:
            _root, target = workspace_target(workspace_root, payload["path"])
            target = str(target)
        result = file_service.save_markdown(target, payload["content"])
        if not isinstance(result, dict) or not result.get("ok"):
            raise RuntimeError("workspace_write_failed")
        if result.get("cancelled"):
            raise RuntimeError("workspace_write_cancelled")
        return {"saved": True, "path": str(result.get("path") or payload["path"])}

    manifest = ElementManifest(
        id="weavien.storage",
        version="1.0.0",
        name="Weavien Workspace Storage",
        operations=(
            OperationContract(
                id="storage.write_markdown",
                inputs={"path": "string", "content": "string"},
                outputs={"saved": "boolean", "path": "string"},
                permissions=("workspace.write",),
                side_effects=True,
            ),
        ),
    )
    return FunctionalElement(manifest, {"storage.write_markdown": write_markdown})


def editor_element(document_api) -> FunctionalElement:
    """Read/propose through DocumentAPI; CM6 remains the only editor authority."""
    def snapshot(payload):
        document_id = str(payload["document_id"])
        current = document_api.store.snapshot(document_id)
        return {"snapshot": current.to_dict()}

    def create_proposal(payload):
        result = document_api.product_proposal_create(
            payload["context_id"], payload["text"], payload["mode"], True)
        return {"proposal": result}

    def selection(payload):
        context = document_api.product_document_context(
            payload["document_id"], payload["revision"], payload["selection"],
            payload["cursor"], "selection", "ofes-selection")
        return {"selection": context.get("selection") or {}, "context_id": context["id"]}

    def proposed_change(payload, mode):
        result = document_api.product_proposal_create(
            payload["context_id"], payload["text"], mode, True)
        return {"proposal": result, "requires_confirmation": True}

    manifest = ElementManifest(
        id="weavien.editor", version="1.0.0", name="Weavien Editor Boundary",
        operations=(
            OperationContract("editor.snapshot", {"document_id": "string"}, {"snapshot": "object"}),
            OperationContract("document.selection", {
                "document_id": "string", "revision": "integer", "selection": "object",
                "cursor": "integer",
            }, {"selection": "object", "context_id": "string"}),
            OperationContract("document.insert", {"context_id": "string", "text": "string"},
                {"proposal": "object", "requires_confirmation": "boolean"},
                permissions=("proposal.create",), side_effects=True),
            OperationContract("document.replace", {"context_id": "string", "text": "string"},
                {"proposal": "object", "requires_confirmation": "boolean"},
                permissions=("proposal.create",), side_effects=True),
            OperationContract("document.transaction", {"context_id": "string", "text": "string", "mode": "string"},
                {"proposal": "object", "requires_confirmation": "boolean"},
                permissions=("proposal.create",), side_effects=True),
            OperationContract(
                "editor.proposal.create",
                {"context_id": "string", "text": "string", "mode": "string"},
                {"proposal": "object"}, permissions=("proposal.create",), side_effects=True,
            ),
        ),
        capabilities=("editor.read", "editor.propose-change"),
        resources=(), ownership="DocumentAPI/EditorBridge",
        state_contract={"content": "file-first", "editor": "CodeMirror6"},
        presentation={"surface": "editor"}, concurrency="serialized",
        primitive_type="editor-adapter",
    )
    return FunctionalElement(manifest, {
        "editor.snapshot": snapshot, "document.selection": selection,
        "document.insert": lambda payload: proposed_change(payload, "insert"),
        "document.replace": lambda payload: proposed_change(payload, "replace"),
        "document.transaction": lambda payload: proposed_change(payload, payload["mode"]),
        "editor.proposal.create": create_proposal,
    }, provider={"authority": "DocumentAPI", "editor": "CodeMirror6"})


def file_element(file_service, workspace_root) -> FunctionalElement:
    """Expose the existing FileSystemService with per-operation confirmation."""
    def require_root():
        root = _workspace_root(workspace_root)
        if root is None or not root.is_dir():
            raise RuntimeError("workspace_required")
        return str(root)

    def require_confirmation(payload):
        if payload.get("confirmed") is not True:
            raise PermissionError("explicit_file_confirmation_required")

    def read(payload):
        root = require_root()
        target = file_service.workspace_path(root, payload["path"])
        return {"content": file_service.read_text(str(target)), "path": str(target)}

    def list_files(payload):
        root = require_root()
        return {"files": file_service.list_markdown_files(
            root, limit=payload["limit"], recursive=payload["recursive"])}

    def create(payload):
        root = require_root(); require_confirmation(payload)
        return {"result": file_service.workspace_create(
            root, payload["parent"], payload["name"], "file")}

    def write(payload):
        root = require_root(); require_confirmation(payload)
        target = file_service.workspace_path(root, payload["path"])
        if not payload["overwrite"]:
            raise PermissionError("overwrite_permission_required")
        result = file_service.save_markdown(str(target), payload["content"])
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "file_write_failed")
        return {"result": result}

    def move(payload):
        root = require_root(); require_confirmation(payload)
        return {"result": file_service.workspace_move(
            root, payload["path"], payload["parent"], name=payload["name"] or None)}

    def delete(payload):
        root = require_root(); require_confirmation(payload)
        return {"result": file_service.workspace_trash(root, payload["path"])}

    operations = (
        OperationContract("file.read", {"path": "string"}, {"content": "string", "path": "string"}),
        OperationContract("file.list", {"limit": "integer", "recursive": "boolean"}, {"files": "array"}),
        OperationContract("file.create", {"parent": "string", "name": "string", "confirmed": "boolean"}, {"result": "object"}, permissions=("workspace.create",), side_effects=True),
        OperationContract("file.write", {"path": "string", "content": "string", "overwrite": "boolean", "confirmed": "boolean"}, {"result": "object"}, permissions=("workspace.write",), side_effects=True),
        OperationContract("file.move", {"path": "string", "parent": "string", "name": "string", "confirmed": "boolean"}, {"result": "object"}, permissions=("workspace.move",), side_effects=True),
        OperationContract("file.delete", {"path": "string", "confirmed": "boolean"}, {"result": "object"}, permissions=("workspace.delete",), side_effects=True),
    )
    return FunctionalElement(ElementManifest(
        id="weavien.files", version="1.0.0", name="Weavien Files",
        operations=operations, ownership="FileSystemService", concurrency="serialized",
        state_contract={"content": "file-first", "root": "active-workspace"},
    ), {"file.read": read, "file.list": list_files, "file.create": create,
        "file.write": write, "file.move": move, "file.delete": delete},
        provider={"authority": "FileSystemService", "instance": id(file_service)})


def document_io_element(importer, office) -> FunctionalElement:
    def convert(payload):
        result = importer.parse(payload["path"])
        return {"document": result if isinstance(result, dict) else {"text": str(result)}}

    def export(fmt, payload):
        method = getattr(office, f"export_{fmt}")
        result = method(payload["content"], payload["filename"], source_path=payload["source_path"] or None)
        return {"result": result}

    operations = (
        OperationContract("document.import", {"path": "string"}, {"document": "object"}),
        OperationContract("document.convert", {"path": "string"}, {"document": "object"}),
        *(OperationContract(f"document.export.{fmt}", {
            "content": "string", "filename": "string", "source_path": "string",
        }, {"result": "object"}, permissions=("document.export",), side_effects=True)
          for fmt in ("html", "pdf", "docx")),
    )
    return FunctionalElement(ElementManifest(
        id="weavien.document-io", version="1.0.0", name="Weavien Import and Export",
        operations=operations, ownership="FormatParserRouter/OfficeExportService",
        concurrency="serialized",
    ), {"document.import": convert, "document.convert": convert,
        **{f"document.export.{fmt}": (lambda payload, fmt=fmt: export(fmt, payload))
           for fmt in ("html", "pdf", "docx")}},
        provider={"authority": "existing-import-export", "importer": id(importer), "office": id(office)})


def workspace_element(host_runtime) -> FunctionalElement:
    manifest = ElementManifest(
        id="weavien.workspace", version="1.0.0", name="Weavien Workspace",
        operations=(OperationContract("workspace.snapshot", {}, {"workspace": "object"}),),
        capabilities=("workspace.discover",), ownership="HostRuntime/FileSystemService",
        state_contract={"source": "FileSystemService"}, concurrency="shared",
        primitive_type="workspace-adapter",
    )
    return FunctionalElement(manifest, {
        "workspace.snapshot": lambda _payload: {"workspace": host_runtime.workspace_snapshot()},
    }, provider={"authority": "FileSystemService"})


def platform_element(plugin_runtime) -> FunctionalElement:
    def present(_state):
        return plugin_runtime.shell_snapshot()

    def dispatch(action):
        if action.get("type") != "command":
            raise ValueError("platform_action_not_supported")
        command_id = str(action.get("command_id") or "")
        arguments = action.get("arguments") or []
        if not isinstance(arguments, list):
            raise TypeError("platform_command_arguments_must_be_array")
        return {"value": plugin_runtime.run_command(command_id, *arguments)}

    return PlatformElement(
        "weavien.platform", "Weavien Platform",
        lambda state: present(state), lambda action: dispatch(action),
    )




def daily_template_element(template_service) -> FunctionalElement:
    """Expose the existing Markdown-backed template service as an autonomous unit."""
    def list_templates(_payload):
        result = template_service.list()
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "daily_template_list_failed")
        return {"templates": result.get("templates", [])}

    def read_template(payload):
        result = template_service.read(payload["template_id"])
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or "daily_template_read_failed")
        return {"template_id": result["id"], "name": result["name"],
                "content": result["content"], "builtin": bool(result["builtin"]),
                "path": result["path"]}

    manifest = ElementManifest(
        id="weavien.daily_templates", version="1.0.0", name="Weavien Daily Templates",
        operations=(
            OperationContract(id="daily_templates.list", inputs={}, outputs={"templates": "array"}),
            OperationContract(id="daily_templates.read", inputs={"template_id": "string"},
                outputs={"template_id": "string", "name": "string", "content": "string",
                         "builtin": "boolean", "path": "string"}),
        ),
    )
    return FunctionalElement(manifest, {
        "daily_templates.list": list_templates, "daily_templates.read": read_template,
    })


def knowledge_element(knowledge_service) -> FunctionalElement:
    """Expose read-only retrieval; original documents remain owned by their sources."""
    def discover(payload):
        query = str(payload["query"]).strip()
        if not query:
            return {"results": []}
        if hasattr(knowledge_service, "retrieve"):
            results = knowledge_service.retrieve("mixed", query, limit=payload["limit"])
        else:
            found = knowledge_service.search(query, limit=payload["limit"])
            results = found.get("results", []) if isinstance(found, dict) else []
        return {"results": [{
            "title": str(item.get("title") or ""),
            "path": str(item.get("path") or ""),
            "snippet": str(item.get("snippet") or ""),
            "sourceKind": str(item.get("sourceKind") or item.get("source_kind") or ""),
        } for item in results[:payload["limit"]]]}

    manifest = ElementManifest(
        id="weavien.knowledge", version="1.0.0", name="Weavien Knowledge Discovery",
        operations=(OperationContract(
            id="knowledge.discover", inputs={"query": "string", "limit": "integer"},
            outputs={"results": "array"},
        ),),
    )
    return FunctionalElement(manifest, {"knowledge.discover": discover})


def rag_element(knowledge_service) -> FunctionalElement:
    def retrieve(payload):
        if hasattr(knowledge_service, "retrieve"):
            rows = knowledge_service.retrieve(payload["mode"], payload["query"], limit=payload["limit"])
        else:
            found = knowledge_service.search(payload["query"], limit=payload["limit"])
            rows = found.get("results", []) if isinstance(found, dict) else []
        return {"results": [dict(item) for item in rows]}

    def search(payload):
        return retrieve({"mode": "mixed", **payload})

    def cite(payload):
        rows = retrieve(payload)["results"]
        return {"citations": [{"id": item.get("id") or item.get("citationId") or "",
            "title": item.get("title") or "", "path": item.get("path") or "",
            "snippet": item.get("snippet") or ""} for item in rows]}

    def context(payload):
        rows = retrieve(payload)["results"]
        text = "\n\n".join(f"[{item.get('id') or item.get('citationId') or index + 1}] "
            f"{item.get('title') or item.get('path') or 'source'}\n{item.get('snippet') or ''}"
            for index, item in enumerate(rows))
        return {"context": text, "results": rows}

    operations = (
        OperationContract("knowledge.search", {"query": "string", "limit": "integer"}, {"results": "array"}),
        OperationContract("knowledge.retrieve", {"mode": "string", "query": "string", "limit": "integer"}, {"results": "array"}),
        OperationContract("knowledge.cite", {"mode": "string", "query": "string", "limit": "integer"}, {"citations": "array"}),
        OperationContract("knowledge.context", {"mode": "string", "query": "string", "limit": "integer"}, {"context": "string", "results": "array"}),
    )
    return FunctionalElement(ElementManifest(
        id="weavien.rag", version="1.0.0", name="Weavien RAG",
        operations=operations, ownership="RagBridge/RagService"),
        {"knowledge.search": search, "knowledge.retrieve": retrieve,
         "knowledge.cite": cite, "knowledge.context": context},
        provider={"authority": "RagBridge", "instance": id(knowledge_service)})


@dataclass
class WeavienOFESRuntime:
    """A local OFES composition over existing Weavien services.

    The elements own no shared lifecycle. The runtime merely registers their
    public manifests and exposes endpoints; the coordinator stores metadata.
    """
    coordinator: OFESCoordinator
    endpoints: LocalEndpointDirectory
    registry: ElementRegistry
    document: FunctionalElement
    ai: FunctionalElement
    storage: FunctionalElement
    daily_templates: FunctionalElement | None = None
    knowledge: FunctionalElement | None = None
    capabilities: CapabilityRegistry | None = None
    editor: FunctionalElement | None = None
    workspace: FunctionalElement | None = None
    files: FunctionalElement | None = None
    document_io: FunctionalElement | None = None
    platform: FunctionalElement | None = None
    plugin_elements: tuple[FunctionalElement, ...] = ()
    intent: object | None = None
    gateway: object | None = None
    lease_journal: object | None = None
    lease_recovery: dict | None = None

    def register_element(self, element: FunctionalElement, *, transport: str = "local") -> FunctionalElement:
        """One atomic/idempotent registration path for every adapter."""
        if element.manifest.id in self.registry.element_ids:
            current = self.registry.get(element.manifest.id)
            if current is element:
                return current
            raise ValueError(f"element_already_registered:{element.manifest.id}")
        self.coordinator.register(element.manifest)
        try:
            self.endpoints.attach(element)
            self.registry.register(element)
            if self.capabilities is not None:
                self.capabilities.register(element.manifest.id, element.manifest,
                    metadata={"transport": transport, "lifecycle": "authority-managed"})
        except Exception:
            try:
                self.endpoints.detach(element.manifest.id)
            except KeyError:
                pass
            try:
                self.registry.unregister(element.manifest.id)
            except KeyError:
                pass
            try:
                self.coordinator.unregister(element.manifest.id)
            except KeyError:
                pass
            raise
        return element

    def adapt_plugins(self, plugin_runtime) -> tuple[FunctionalElement, ...]:
        from .plugin_adapters import register_plugin_runtime_elements
        self.plugin_elements = register_plugin_runtime_elements(self, plugin_runtime)
        return self.plugin_elements

    def create_summary_composition(self, *, authorized: bool = False) -> "DocumentSummaryComposition":
        if authorized is not True:
            raise PermissionError("relation_activation_requires_authorization")
        composition = Composition(
            composition_id="weavien.document-summary",
            name="Document Summary",
            registry=self.registry,
            input_schema={"document_id": "string", "output_path": "string"},
            steps=(
                CompositionStep(
                    "weavien.document", "document.read",
                    (("document_id", "input", "document_id"),),
                ),
                CompositionStep(
                    "weavien.ai", "ai.summarize",
                    (("content", "previous", "content"),),
                ),
                CompositionStep(
                    "weavien.storage", "storage.write_markdown",
                    (("path", "input", "output_path"),
                     ("content", "previous", "summary")),
                ),
            ),
            output_schema={"saved": "boolean", "path": "string"},
            coordinator=self.coordinator,
            endpoints=self.endpoints,
        )
        relation_ids = []
        relation_specs = (
            ("weavien.document", "document.read", "weavien.ai", "ai.summarize",
             (("content", "content"),)),
            ("weavien.ai", "ai.summarize", "weavien.storage", "storage.write_markdown",
             (("content", "summary"),)),
        )
        try:
            for source, source_op, target, target_op, field_map in relation_specs:
                proposed = self.coordinator.propose_relation(
                    RelationSpec(
                        source, source_op, target, target_op, field_map,
                        purpose="document-summary",
                    ),
                    created_by="weavien-user",
                )
                relation_ids.append(proposed.id)
                self.coordinator.establish_relation(
                    proposed.id, authorized_by="weavien-user",
                    permissions=proposed.required_permissions)
            composition.bind_relation_ids(relation_ids)
        except Exception:
            # Roll back relationship metadata only. Member elements remain intact.
            composition.dissolve()
            for relation_id in relation_ids:
                self.coordinator.dissolve_relation(relation_id)
            raise
        return DocumentSummaryComposition(composition, self.coordinator, tuple(relation_ids))

    def create_knowledge_daily_composition(self, *, authorized: bool = False):
        if authorized is not True:
            raise PermissionError("relation_activation_requires_authorization")
        if self.daily_templates is None or self.knowledge is None:
            raise RuntimeError("daily_templates_and_knowledge_elements_required")
        composition = Composition(
            composition_id="weavien.knowledge-to-daily-plan",
            name="Knowledge to Daily Plan",
            registry=self.registry,
            input_schema={"query": "string", "template_id": "string", "limit": "integer"},
            steps=(
                CompositionStep("weavien.knowledge", "knowledge.discover",
                    (("query", "input", "query"), ("limit", "input", "limit"))),
                CompositionStep("weavien.daily_templates", "daily_templates.read",
                    (("template_id", "input", "template_id"),)),
                CompositionStep("weavien.ai", "ai.create_daily_plan",
                    (("query", "input", "query"), ("sources", "step:0", "results"),
                     ("template", "step:1", "content"))),
            ),
            output_schema={"plan": "string", "sources": "array"},
            coordinator=self.coordinator, endpoints=self.endpoints,
        )
        relation_ids = []
        specs = (
            ("weavien.knowledge", "knowledge.discover", "weavien.ai", "ai.create_daily_plan", (("sources", "results"),)),
            ("weavien.daily_templates", "daily_templates.read", "weavien.ai", "ai.create_daily_plan", (("template", "content"),)),
        )
        try:
            for source, source_op, target, target_op, field_map in specs:
                proposed = self.coordinator.propose_relation(
                    RelationSpec(source, source_op, target, target_op, field_map, purpose="knowledge-to-daily-plan"),
                    created_by="weavien-user")
                relation_ids.append(proposed.id)
                self.coordinator.establish_relation(
                    proposed.id, authorized_by="weavien-user",
                    permissions=proposed.required_permissions)
            composition.bind_relation_ids(relation_ids)
        except Exception:
            composition.dissolve()
            for relation_id in relation_ids:
                self.coordinator.dissolve_relation(relation_id)
            raise
        return KnowledgeDailyComposition(composition, self.coordinator, tuple(relation_ids))

    def replace_element(self, replacement: FunctionalElement, *, authorized: bool = False) -> FunctionalElement:
        """Swap an implementation while preserving element identity and public operation contracts."""
        if authorized is not True:
            raise PermissionError("element_replacement_requires_authorization")
        element_id = replacement.manifest.id
        current = self.registry.get(element_id)
        old_contracts = {
            op.id: (dict(op.inputs), dict(op.outputs), tuple(op.permissions))
            for op in current.manifest.operations
        }
        new_contracts = {
            op.id: (dict(op.inputs), dict(op.outputs), tuple(op.permissions))
            for op in replacement.manifest.operations
        }
        if old_contracts != new_contracts:
            raise ValueError("replacement_contract_incompatible")

        detached_endpoint = self.endpoints.detach(element_id)
        detached_registry = self.registry.unregister(element_id)
        try:
            self.coordinator.replace_manifest(replacement.manifest)
            self.registry.register(replacement)
            self.endpoints.attach(replacement)
            for relation in self.coordinator.relations():
                if (element_id in (relation.spec.source_element, relation.spec.target_element)
                        and relation.state.value == "suspended"):
                    self.coordinator.resume_relation(relation.id, authorized=True)
        except Exception:
            # Restore the previous implementation and its public metadata on any failed swap.
            try:
                self.endpoints.detach(element_id)
            except KeyError:
                pass
            try:
                self.registry.unregister(element_id)
            except KeyError:
                pass
            self.coordinator.replace_manifest(detached_endpoint.manifest)
            self.registry.register(detached_registry)
            self.endpoints.attach(detached_endpoint)
            for relation in self.coordinator.relations():
                if (element_id in (relation.spec.source_element, relation.spec.target_element)
                        and relation.state.value == "suspended"):
                    self.coordinator.resume_relation(relation.id, authorized=True)
            raise

        if self.capabilities is not None:
            try:
                self.capabilities.mark_offline(element_id)
            except KeyError:
                pass
            self.capabilities.register(element_id, replacement.manifest,
                                       metadata={"transport": "endpoint", "lifecycle": "runtime-managed"})

        if element_id == "weavien.knowledge":
            self.knowledge = replacement
        elif element_id == "weavien.daily_templates":
            self.daily_templates = replacement
        elif element_id == "weavien.ai":
            self.ai = replacement
        elif element_id == "weavien.document":
            self.document = replacement
        elif element_id == "weavien.storage":
            self.storage = replacement
        return detached_endpoint

    def detach_element(self, element_id: str) -> FunctionalElement:
        """Detach an endpoint and public registration without destroying the unit."""
        detached = self.endpoints.detach(element_id)
        self.registry.unregister(element_id)
        self.coordinator.unregister(element_id)
        if self.capabilities is not None:
            try:
                self.capabilities.mark_offline(element_id)
            except KeyError:
                pass
        return detached


@dataclass
class DocumentSummaryComposition:
    composition: Composition
    coordinator: OFESCoordinator
    relation_ids: tuple[str, ...]

    def invoke(self, document_id: str, output_path: str, *,
               permissions: frozenset[str] = frozenset()) -> dict:
        context = InvocationContext(permissions=permissions)
        return self.composition.invoke(
            {"document_id": document_id, "output_path": output_path},
            context,
        )

    def dissolve(self) -> None:
        self.composition.dissolve()
        for relation_id in self.relation_ids:
            self.coordinator.dissolve_relation(relation_id)


@dataclass
class KnowledgeDailyComposition:
    composition: Composition
    coordinator: OFESCoordinator
    relation_ids: tuple[str, ...]

    def invoke(self, query: str, template_id: str, *, limit: int = 5) -> dict:
        return self.composition.invoke({"query": query, "template_id": template_id, "limit": limit})

    def dissolve(self) -> None:
        self.composition.dissolve()
        for relation_id in self.relation_ids:
            self.coordinator.dissolve_relation(relation_id)


def build_weavien_ofes_runtime(workspace, ai_service, file_service, *, workspace_root=None,
                               daily_template_service=None, knowledge_service=None,
                               document_api=None, workspace_service=None, plugin_runtime=None,
                               document_importer=None, office_service=None,
                               event_sink=None, lease_journal_path=None) -> WeavienOFESRuntime:
    """Adapt real Weavien services without changing their internal implementations."""
    elements = [
        document_element(workspace),
        ai_element(ai_service),
        storage_element(file_service, workspace_root),
    ]
    daily_templates = daily_template_element(daily_template_service) if daily_template_service else None
    knowledge = knowledge_element(knowledge_service) if knowledge_service else None
    if daily_templates is not None:
        elements.append(daily_templates)
    if knowledge is not None:
        elements.append(knowledge)
    from .lease_store import LeaseJournal
    journal = None
    if lease_journal_path:
        try:
            journal = LeaseJournal(lease_journal_path)
        except Exception as error:  # A broken journal must not block startup.
            journal = None
            lease_journal_error = f"{type(error).__name__}: {error}"
    coordinator = OFESCoordinator(lease_journal=journal)
    endpoints = LocalEndpointDirectory()
    registry = ElementRegistry()
    capabilities = CapabilityRegistry()
    for element in elements:
        coordinator.register(element.manifest)
        endpoints.attach(element)
        registry.register(element)
        capabilities.register(element.manifest.id, element.manifest,
                               metadata={"transport": "local", "lifecycle": "runtime-managed"})
    runtime = WeavienOFESRuntime(
        coordinator=coordinator,
        endpoints=endpoints,
        registry=registry,
        document=elements[0],
        ai=elements[1],
        storage=elements[2],
        daily_templates=daily_templates,
        knowledge=knowledge,
        capabilities=capabilities,
        lease_journal=journal,
    )
    if journal is not None:
        # Process-restart recovery: interrupted releases become retryable and
        # unbound handlers are reported; permission grants are never restored.
        try:
            runtime.lease_recovery = coordinator.recover_leases()
        except Exception as error:
            runtime.lease_recovery = {"ok": False, "restored": 0,
                                      "error": f"{type(error).__name__}: {error}"}
    if document_api is not None:
        runtime.editor = runtime.register_element(editor_element(document_api))
    if workspace_service is not None:
        runtime.workspace = runtime.register_element(workspace_element(workspace_service))
    if workspace_root:
        runtime.files = runtime.register_element(file_element(file_service, workspace_root))
    if knowledge_service is not None:
        runtime.register_element(rag_element(knowledge_service))
    if document_importer is not None and office_service is not None:
        runtime.document_io = runtime.register_element(
            document_io_element(document_importer, office_service))
    if plugin_runtime is not None:
        runtime.platform = runtime.register_element(platform_element(plugin_runtime))
        runtime.adapt_plugins(plugin_runtime)
    from .intent import IntentCompositionService
    runtime.intent = IntentCompositionService(runtime)
    from .capability_gateway import CapabilityGateway
    runtime.gateway = CapabilityGateway(runtime, event_sink=event_sink)
    return runtime