"""Adapters from OFES protocols to Weavien's real knowledge, AI and file services."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from threading import RLock
from typing import Any, Mapping

from .composition_engine import CompositionEngine, CompositionExecutionError
from .contracts import (ElementManifest, InvocationContext, OperationContract,
                        ResourceRequirement)
from .coordinator import LocalEndpointDirectory, OFESCoordinator, RelationSpec, RelationState
from .element import FunctionalElement
from .knowledge_unit import KnowledgeUnit


def _relation_actions(state) -> list[str]:
    value = getattr(state, "value", state)
    return {
        "proposed": ["authorize_relation", "release_relation"],
        "validating": ["authorize_relation", "release_relation"],
        "active": ["pause_relation", "release_relation"],
        "paused": ["resume_relation", "release_relation"],
        "suspended": ["resume_relation", "release_relation"],
        "failed": ["recover_relation", "release_relation"],
    }.get(value, [])
from .presentation import InputField, OutputView, PresentationManifest
from .weavien_adapters import storage_element, workspace_target
from .workbench import WorkbenchElement


def _json_object(text: str) -> dict[str, Any]:
    value = str(text or "").strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        value = "\n".join(lines).strip()
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        # Bounded repair for common local-model wrappers. Extract one object
        # and remove trailing commas only; schema validation still follows.
        start, end = value.find("{"), value.rfind("}")
        if start < 0 or end <= start:
            raise
        candidate = re.sub(r",\s*([}\]])", r"\1", value[start:end + 1])
        parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("ai_analysis_response_must_be_object")
    return parsed


def _source_view(item: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "citationId": str(item.get("citationId") or ""),
        "sourceKind": str(item.get("sourceKind") or ""),
        "sourceId": str(item.get("sourceId") or ""),
        "documentId": item.get("documentId"),
        "revision": item.get("revision"),
        "title": str(item.get("title") or ""),
        "path": str(item.get("path") or ""),
        "headingPath": str(item.get("headingPath") or ""),
        "snippet": str(item.get("snippet") or ""),
        "score": float(item.get("score") or 0.0),
        "charStart": item.get("charStart"),
        "charEnd": item.get("charEnd"),
    }


def real_knowledge_element(rag_bridge) -> FunctionalElement:
    unit = KnowledgeUnit(rag_bridge)
    unit.start()

    def availability():
        available = bool(getattr(rag_bridge, "available", False))
        return {
            "available": available,
            "state": "ready" if available else "degraded",
            "reason": "" if available else "knowledge_provider_unavailable",
            "mode": "mixed",
        }

    def search(payload):
        topic = str(payload["topic"]).strip()
        if not topic:
            raise ValueError("research_topic_required")
        result = unit.execute(topic, {"mode": "mixed"}, {"limit": 8})
        if result["execution_status"] != "completed":
            code = str(result["diagnostics"].get("code") or "knowledge_retrieval_failed")
            detail = str(result["diagnostics"].get("detail") or "")
            raise RuntimeError(code + ((":" + detail) if detail else ""))
        code = str(result["diagnostics"].get("code") or "")
        # Keep established Composition error semantics for unavailable scopes
        # and stores.  Only a genuine no-match is normal Knowledge output.
        if code not in {"ready", "knowledge_no_match"}:
            detail = str(result["diagnostics"].get("detail") or "")
            raise RuntimeError(code + ((":" + detail) if detail else ""))
        found = result["citations"]
        retrieval_state = result["diagnostics"].get("retrieval_state", {})
        sources = [_source_view(item) for item in found]
        return {"research": {
            "topic": topic,
            "sources": sources,
            "status": result["result_status"],
            "provider": "weavien.rag-knowledge",
            "retrievalMode": "mixed",
            "retrievalState": retrieval_state,
            "message": ("knowledge_no_match" if result["result_status"] == "no_match" else ""),
        }}

    manifest = ElementManifest(
        "unit.knowledge", "1.8.0", "Knowledge",
        (OperationContract("knowledge.search", {"topic": "string"}, {"research": "object"}),),
        capabilities=("knowledge.retrieve", "source.trace"),
        permissions=("knowledge.read",),
        resources=(ResourceRequirement(
            "weavien.rag-knowledge", "local-index", True,
            "Weavien RAG Knowledge and workspace note indexes",
        ),),
    )
    return FunctionalElement(
        manifest, {"knowledge.search": search}, availability_probe=availability,
        provider={"id": "weavien.rag-knowledge", "kind": "local", "mock": False},
    )


def real_ai_analysis_element(ai_service) -> FunctionalElement:
    def availability():
        status = ai_service.status()
        health = status.get("health") if isinstance(status, dict) else {}
        health = health if isinstance(health, dict) else {}
        available = health.get("ok") is True
        provider = str(status.get("provider") or "unknown")
        reason = ""
        if not available:
            reason = ("ai_model_not_loaded" if provider == "llama.cpp"
                      and status.get("modelExists") is not True else "ai_provider_unavailable")
        return {
            "available": available,
            "state": str(health.get("state") or ("ready" if available else "degraded")),
            "reason": reason,
            "provider": provider,
            "local": provider == "llama.cpp",
            "loaded": bool(status.get("loaded")),
        }

    def analyse(payload):
        research = dict(payload["research"])
        sources = list(research.get("sources") or [])
        if not sources:
            raise RuntimeError("knowledge_no_match")
        source_payload = [{
            "citationId": item.get("citationId"), "title": item.get("title"),
            "path": item.get("path"), "headingPath": item.get("headingPath"),
            "snippet": item.get("snippet"),
        } for item in sources]
        messages = [
            {"role": "system", "content": (
                "你是资料分析单元。只依据给定资料输出 JSON 对象。"
                "facts 中每项必须含 statement 和 citations；citations 只能使用提供的 citationId。"
                "inferences 必须明确是推断；uncertainties、conflicts、risks、"
                "relationships 和 open_questions 都必须是数组。"
                "不得把推断写入 facts，不得输出 Markdown 代码围栏。"
            )},
            {"role": "user", "content": json.dumps({
                "userGoal": research.get("topic"),
                "retrievalContext": research.get("retrievalState") or {},
                "sources": source_payload,
                "evidenceFragments": [item.get("snippet") for item in source_payload],
                "analysisRequirements": "区分事实、推断、不确定事项、冲突证据、风险和待核实问题",
                "schema": {
                    "facts": [{"statement": "string", "citations": ["N1"]}],
                    "inferences": [{"statement": "string", "citations": ["N1"]}],
                    "uncertainties": ["string"], "conflicts": ["string"],
                    "risks": [{"statement": "string", "citations": ["N1"]}],
                    "relationships": ["string"], "open_questions": ["string"],
                },
            }, ensure_ascii=False)},
        ]
        response = None
        raw_response = ""
        recovery_applied = False
        for attempt in range(2):
            response = ai_service.chat(messages)
            if isinstance(response, dict):
                if response.get("ok") is False:
                    raise RuntimeError(
                        "ai_provider_request_failed:" +
                        str(response.get("error") or response.get("message") or "unknown_provider_error")
                    )
                text = response.get("text")
            else:
                text = response
            raw_response = str(text or "")
            try:
                parsed = _json_object(raw_response)
                for required in ("facts", "inferences", "relationships", "open_questions"):
                    if required not in parsed or not isinstance(parsed.get(required), list):
                        raise ValueError(f"missing_or_invalid_field:{required}")
                break
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                if attempt:
                    preview = raw_response.strip().replace("\n", " ")[:240]
                    raise ValueError(
                        "ai_analysis_invalid_json:模型两次未返回符合约定的 JSON；"
                        f"response_preview={preview!r}"
                    ) from exc
                recovery_applied = True
                messages = [
                    {"role": "system", "content": (
                        "Return exactly one compact JSON object and nothing else. Use these seven keys: "
                        "facts, inferences, uncertainties, conflicts, risks, relationships, open_questions. "
                        "At most one short item per array. facts/inferences/risks items use "
                        "{statement:string,citations:[citationId]}; other arrays contain strings. "
                        "Use only supplied evidence. Empty arrays are valid."
                    )},
                    {"role": "user", "content": json.dumps({
                        "userGoal": research.get("topic"),
                        "evidence": [{"citationId": item.get("citationId"),
                                      "snippet": item.get("snippet")} for item in source_payload],
                    }, ensure_ascii=False)},
                ]
        valid_ids = {str(item.get("citationId")) for item in sources if item.get("citationId")}

        def claims(name: str, *, facts: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            accepted, demoted = [], []
            for raw in parsed.get(name) or []:
                item = raw if isinstance(raw, dict) else {"statement": str(raw), "citations": []}
                statement = str(item.get("statement") or "").strip()
                citations = [str(value) for value in item.get("citations") or []
                             if str(value) in valid_ids]
                if not statement:
                    continue
                normalized = {"statement": statement, "citations": citations}
                if facts and not citations:
                    normalized["reason"] = "model_fact_without_valid_source"
                    demoted.append(normalized)
                else:
                    accepted.append(normalized)
            return accepted, demoted

        facts, demoted = claims("facts", facts=True)
        inferences, _ = claims("inferences", facts=False)
        inferences.extend(demoted)
        risks, risk_demoted = claims("risks", facts=True)
        inferences.extend(risk_demoted)
        status = response.get("status", {}) if isinstance(response, dict) else {}
        return {"analysis": {
            "topic": research.get("topic"),
            "facts": facts,
            "inferences": inferences,
            "uncertainties": [str(x) for x in parsed.get("uncertainties") or [] if str(x).strip()],
            "conflicts": [str(x) for x in parsed.get("conflicts") or [] if str(x).strip()],
            "risks": risks,
            "relationships": [str(x) for x in parsed.get("relationships") or [] if str(x).strip()],
            "openQuestions": [str(x) for x in parsed.get("open_questions") or [] if str(x).strip()],
            "sources": sources,
            "provider": {
                "id": str(status.get("provider") or getattr(getattr(ai_service, "provider", None), "id", "unknown")),
                "mock": bool(getattr(ai_service, "is_mock", False)),
                "realModelOutput": not bool(getattr(ai_service, "is_mock", False)),
                "inferenceSucceeded": True,
                "structuredValidated": True,
                "recoveryApplied": recovery_applied,
            },
            "rawResponse": raw_response,
            "status": "ready",
        }}

    manifest = ElementManifest(
        "unit.analysis", "1.8.0", "AI Analysis",
        (OperationContract("analysis.run", {"research": "object"}, {"analysis": "object"}),),
        capabilities=("ai.analyse", "fact.inference.separation", "source.trace"),
        resources=(ResourceRequirement(
            "weavien.ai-provider", "model-provider", True,
            "Configured Weavien AI Provider; local llama.cpp is preferred",
        ),),
    )
    provider_id = str(getattr(getattr(ai_service, "provider", None), "id", "configured-ai"))
    return FunctionalElement(
        manifest, {"analysis.run": analyse}, availability_probe=availability,
        provider={"id": provider_id, "kind": "ai", "mock": bool(getattr(ai_service, "is_mock", False))},
    )


def knowledge_summary_element() -> FunctionalElement:
    def create(payload):
        analysis = dict(payload["analysis"])
        topic = str(analysis.get("topic") or "未命名研究")
        lines = [f"# {topic}：知识摘要", "", "> 本文为 OFES 生成的建议预览，未写入原始资料。", ""]
        lines.extend(["## 核心事实", ""])
        facts = list(analysis.get("facts") or [])
        lines.extend([f"- {item['statement']}（来源：{', '.join(item.get('citations') or [])}）" for item in facts]
                     or ["- 暂无具有有效来源引用的事实。"])
        lines.extend(["", "## AI 推断", ""])
        inferences = list(analysis.get("inferences") or [])
        lines.extend([f"- {item['statement']}（依据：{', '.join(item.get('citations') or []) or '模型未给出有效引用'}）"
                      for item in inferences] or ["- 暂无推断。"])
        lines.extend(["", "## 观点关系", ""])
        lines.extend([f"- {item}" for item in analysis.get("relationships") or []] or ["- 暂无。"])
        lines.extend(["", "## 尚待验证的问题", ""])
        lines.extend([f"- {item}" for item in analysis.get("openQuestions") or []] or ["- 暂无。"])
        lines.extend(["", "## 不确定事项与冲突证据", ""])
        uncertain = [*(analysis.get("uncertainties") or []), *(analysis.get("conflicts") or [])]
        lines.extend([f"- {item}" for item in uncertain] or ["- 暂无。"]) 
        lines.extend(["", "## 风险", ""])
        lines.extend([f"- {item['statement']}（来源：{', '.join(item.get('citations') or [])}）"
                      for item in analysis.get("risks") or []] or ["- 暂无。"]) 
        lines.extend(["", "## 原始资料", ""])
        for source in analysis.get("sources") or []:
            location = str(source.get("path") or source.get("title") or "未知来源")
            heading = f" · {source.get('headingPath')}" if source.get("headingPath") else ""
            lines.append(f"- [{source.get('citationId')}] {location}{heading}")
        return {"markdown": "\n".join(lines).rstrip() + "\n"}

    manifest = ElementManifest(
        "unit.summary", "1.8.0", "Knowledge Summary",
        (OperationContract("summary.create", {"analysis": "object"}, {"markdown": "string"}),),
        capabilities=("markdown.summarize", "proposal.preview"),
    )
    return FunctionalElement(
        manifest, {"summary.create": create},
        provider={"id": "ofes.markdown-summary", "kind": "builtin", "mock": False},
    )


def document_writer_element(ai_service=None) -> FunctionalElement:
    """Optional AI-assisted report drafter; persistence remains a separate user action."""
    def availability():
        if ai_service is None:
            return {"available": True, "state": "ready", "reason": ""}
        status = ai_service.status()
        health = status.get("health") if isinstance(status, dict) else {}
        health = health if isinstance(health, dict) else {}
        available = health.get("ok") is True
        return {"available": available,
                "state": str(health.get("state") or ("ready" if available else "degraded")),
                "reason": "" if available else "ai_provider_unavailable",
                "provider": str(status.get("provider") or "unknown")}

    def preview(payload):
        source = str(payload["markdown"])
        draft = source
        drafting = {"ai_assisted": False, "fallback_reason": ""}
        if ai_service is not None:
            try:
                response = ai_service.chat([
                    {"role": "system", "content": (
                        "你是专业报告编辑。将输入 Markdown 整理为清晰、严谨、可审阅的专业报告。"
                        "不得添加输入中不存在的事实、数字、人物、日期或结论。"
                        "必须保留所有 [N数字] 来源标记，不能编造新标记。"
                        "必须保留核心事实、AI 推断、待核实问题之间的区别。"
                        "输出完整 Markdown，不要解释编辑过程。"
                    )},
                    {"role": "user", "content": source},
                ])
                candidate = response.get("text") if isinstance(response, dict) else response
                candidate = str(candidate or "").strip()
                import re
                source_ids = set(re.findall(r"\[N\d+\]", source))
                draft_ids = set(re.findall(r"\[N\d+\]", candidate))
                if candidate and source_ids.issubset(draft_ids) and draft_ids.issubset(source_ids):
                    draft = candidate
                    drafting = {"ai_assisted": True, "fallback_reason": ""}
                else:
                    drafting["fallback_reason"] = "citation_marker_validation_failed"
            except Exception as exc:
                drafting["fallback_reason"] = f"ai_drafting_unavailable:{type(exc).__name__}"
        return {"document": {
            "markdown": draft, "status": "preview",
            "requiresConfirmation": True, "drafting": drafting,
        }}

    manifest = ElementManifest(
        "unit.document-writer", "1.1.0", "Document Writer",
        (OperationContract("document.preview", {"markdown": "string"}, {"document": "object"}),),
        capabilities=("document.draft", "citation.preservation-check", "user-confirmed-write"),
        resources=(ResourceRequirement(
            "weavien.ai-provider", "model-provider", False,
            "Used for optional report polishing; deterministic source Markdown is retained on failure",
        ), ResourceRequirement(
            "weavien.files", "file-service", False,
            "Required only when the user confirms saving a preview",
        )),
    )
    provider_id = str(getattr(getattr(ai_service, "provider", None), "id", "weavien.markdown-drafter"))
    return FunctionalElement(
        manifest, {"document.preview": preview}, availability_probe=availability,
        provider={"id": provider_id, "kind": "ai-assisted", "mock": bool(getattr(ai_service, "is_mock", False))},
    )


class _ScopedCoordinator:
    """View of a shared coordinator restricted to one workbench's members.

    Relation records remain in the host-owned coordinator, while each
    CompositionEngine sees only edges whose endpoints belong to its scope.
    This prevents unrelated application compositions from contaminating a
    workbench topology.
    """
    def __init__(self, base, element_ids):
        self.base = base
        self.element_ids = set(element_ids)

    def __getattr__(self, name):
        # Preserve coordinator extension points (e.g. manifest replacement)
        # while keeping graph reads scoped through the methods above.
        return getattr(self.base, name)

    @property
    def revision(self):
        return self.base.revision

    def register(self, manifest):
        result = self.base.register(manifest)
        self.element_ids.add(manifest.id)
        return result

    def unregister(self, element_id):
        result = self.base.unregister(element_id)
        self.element_ids.discard(element_id)
        return result

    def manifest(self, element_id):
        if element_id not in self.element_ids:
            raise KeyError(f"element_not_found:{element_id}")
        return self.base.manifest(element_id)

    def relations(self, include_dissolved=False):
        return tuple(r for r in self.base.relations(include_dissolved=include_dissolved)
                     if r.spec.source_element in self.element_ids
                     and r.spec.target_element in self.element_ids)

    def relationship_suggestions(self, *, target_element=None):
        if target_element and target_element not in self.element_ids:
            return ()
        return tuple(item for item in self.base.relationship_suggestions(target_element=target_element)
                     if item["source_element"] in self.element_ids
                     and item["target_element"] in self.element_ids)

    def propose_relation(self, *args, **kwargs):
        return self.base.propose_relation(*args, **kwargs)

    def authorize_relation(self, *args, **kwargs):
        return self.base.authorize_relation(*args, **kwargs)

    def activate_relation(self, *args, **kwargs):
        return self.base.activate_relation(*args, **kwargs)

    def suspend_relation(self, *args, **kwargs):
        return self.base.suspend_relation(*args, **kwargs)

    def pause_relation(self, *args, **kwargs):
        return self.base.pause_relation(*args, **kwargs)

    def resume_relation(self, *args, **kwargs):
        return self.base.resume_relation(*args, **kwargs)

    def dissolve_relation(self, *args, **kwargs):
        return self.base.dissolve_relation(*args, **kwargs)

    def release_relation(self, *args, **kwargs):
        return self.base.release_relation(*args, **kwargs)

    def recover_relation(self, *args, **kwargs):
        return self.base.recover_relation(*args, **kwargs)


class AutonomousWorkbenchService:
    """Generic relation-driven workbench; it knows contracts, not unit roles."""

    def __init__(self, elements: tuple[WorkbenchElement, ...], coordinator: OFESCoordinator,
                 endpoints: LocalEndpointDirectory, operations: Mapping[str, str], *,
                 file_service=None, workspace_root: str | None = None,
                 registry=None, capabilities=None, ai_service=None, knowledge_bridge=None):
        self.elements = {item.element.manifest.id: item for item in elements}
        self.coordinator, self.endpoints = coordinator, endpoints
        # Optional host-owned registries let the main application share one OFES
        # topology/endpoint directory with its legacy Weavien adapters. Standalone
        # labs keep their isolated in-memory registries.
        self.registry, self.capabilities = registry, capabilities
        self.ai_service = ai_service
        self.knowledge_bridge = knowledge_bridge
        self.operations = dict(operations)
        self.engine = CompositionEngine(coordinator, endpoints)
        self.file_service = file_service
        self.workspace_root = workspace_root
        self.storage = storage_element(file_service, workspace_root) if file_service is not None else None
        self.last_execution: dict[str, Any] | None = None
        self.last_error: dict[str, Any] | None = None
        self.last_save: dict[str, Any] | None = None
        self._progress: list[dict[str, Any]] = []
        self._state_lock = RLock()

    def register_element(self, item: WorkbenchElement, operation_id: str) -> None:
        element_id = item.element.manifest.id
        self.coordinator.register(item.element.manifest)
        try:
            self.endpoints.attach(item.element)
            if self.registry is not None:
                self.registry.register(item.element)
            if self.capabilities is not None:
                self.capabilities.register(element_id, item.element.manifest,
                    metadata={"transport": "local", "lifecycle": "runtime-managed"})
        except Exception:
            try:
                self.endpoints.detach(element_id)
            except (KeyError, ValueError):
                pass
            try:
                self.coordinator.unregister(element_id)
            except (KeyError, ValueError):
                pass
            raise
        self.elements[element_id] = item
        self.operations[element_id] = operation_id

    def replace_element(self, item: WorkbenchElement) -> None:
        element_id = item.element.manifest.id
        if element_id not in self.elements:
            raise KeyError(f"element_not_found:{element_id}")
        self.coordinator.replace_manifest(item.element.manifest)
        self.endpoints.detach(element_id)
        self.endpoints.attach(item.element)
        self.elements[element_id] = item

    def _graph(self):
        relations = self.engine.active_relations()
        order = self.engine.topology() if relations else ()
        incoming = {node: [] for node in order}
        for relation in relations:
            incoming[relation.spec.target_element].append(relation)
        roots = tuple(node for node in order if not incoming[node])
        complete = bool(order)
        for node in order:
            operation = self.coordinator.manifest(node).operation(self.operations[node])
            mapped = {target for relation in incoming[node] for target, _source in relation.spec.field_map}
            if node not in roots and set(operation.inputs) != mapped:
                complete = False
        available = all(self.elements[node].element.availability["available"] for node in order)
        return order, roots, complete and available

    def _knowledge_scope_state(self) -> dict[str, Any]:
        bridge = self.knowledge_bridge
        if bridge is None or not getattr(bridge, "available", False):
            return {"available": False, "code": "knowledge_provider_unavailable", "path": "",
                    "message": "Weavien 知识检索服务不可用，请检查知识插件是否启用。"}
        try:
            diagnostic = bridge.diagnostics()
        except Exception as exc:  # noqa: BLE001 - presentation must remain available
            return {"available": False, "code": "knowledge_retrieval_failed", "path": "",
                    "message": f"无法读取知识库状态：{type(exc).__name__}: {exc}"}
        path = str(diagnostic.get("scope") or "")
        source_count = int(diagnostic.get("sourceCount") or 0)
        available = bool(path) or source_count > 0
        code = "ready" if available else "knowledge_scope_unavailable"
        return {
            "available": available, "code": code, "path": path,
            "sourceCount": source_count,
            "pending": int(diagnostic.get("pending") or 0),
            "message": "知识检索范围已就绪。" if available else
                "尚未选择可读取的 Workspace。请选择工作空间，Weavien 将通过现有 RAG 服务建立笔记索引。不会扫描应用目录或其他未授权目录。",
        }

    def present(self) -> dict[str, Any]:
        order, roots, graph_can_execute = self._graph()
        knowledge_scope = self._knowledge_scope_state()
        can_execute = graph_can_execute and knowledge_scope["available"]
        active_ids = set(order)
        execution_outputs = (self.last_execution or {}).get("outputs", {})
        ordered_ids = [*order, *sorted(set(self.elements) - active_ids)]
        relations = self.coordinator.relations(include_dissolved=True)
        upstream = {element_id: [] for element_id in self.elements}
        downstream = {element_id: [] for element_id in self.elements}
        for relation in relations:
            if relation.state == RelationState.ACTIVE:
                downstream[relation.spec.source_element].append(relation.spec.target_element)
                upstream[relation.spec.target_element].append(relation.spec.source_element)
        units = []
        for element_id in ordered_ids:
            item = self.elements[element_id]
            ui, manifest, state = item.presentation, item.element.manifest, item.element.state
            units.append({
                "kind": "element", "element_id": element_id, "title": ui.title,
                "description": ui.description, "layout": ui.layout,
                "operation_id": ui.operation_id,
                "inputs": [{"id": x.id, "label": x.label, "type": x.control,
                            "value_type": x.value_type, "required": x.required,
                            "placeholder": x.placeholder, "options": list(x.options)} for x in ui.inputs],
                "outputs": [{"id": x.id, "label": x.label, "type": x.view,
                             "value_type": x.value_type} for x in ui.outputs],
                "status": state, "active": element_id in active_ids,
                "enabled": element_id in roots and can_execute,
                "values": execution_outputs.get(element_id, {}),
                "capabilities": list(manifest.declared_capabilities),
                "permissions": list(manifest.permissions),
                "ownership": manifest.ownership,
                "dependencies": list(manifest.dependencies),
                "resources": [{"id": resource.id, "kind": resource.kind,
                               "required": resource.required} for resource in manifest.resources],
                "concurrency": manifest.concurrency,
                "presentation": dict(manifest.presentation),
                "upstream": sorted(upstream[element_id]),
                "downstream": sorted(downstream[element_id]),
            })
        relation_views = [{
            "id": r.id, "source": r.spec.source_element,
            "source_operation": r.spec.source_operation,
            "target": r.spec.target_element, "target_operation": r.spec.target_operation,
            "field_map": [{"target": target, "source": source} for target, source in r.spec.field_map],
            "purpose": r.spec.purpose, "state": r.state.value,
            "authorized": bool(r.authorized_by), "version": r.version,
            "required_permissions": list(r.required_permissions),
            "history": [{"sequence": event.sequence, "state": event.state.value,
                         "action": event.action, "actor": event.actor,
                         "timestamp": event.timestamp} for event in r.history],
            "error": r.error,
            "allowed_actions": _relation_actions(r.state),
        } for r in relations]
        data_sources = []
        for output in execution_outputs.values():
            research = output.get("research") if isinstance(output, dict) else None
            if isinstance(research, dict):
                data_sources.extend(research.get("sources") or [])
        catalog = []
        if self.registry is not None:
            for element_id in self.registry.element_ids:
                element = self.registry.get(element_id)
                manifest = element.manifest
                catalog.append({
                    "element_id": element_id, "name": manifest.name,
                    "version": manifest.version,
                    "capabilities": list(manifest.declared_capabilities),
                    "operations": [{"id": operation.id, "inputs": dict(operation.inputs),
                                    "outputs": dict(operation.outputs),
                                    "permissions": list(operation.permissions),
                                    "side_effects": operation.side_effects}
                                   for operation in manifest.operations],
                    "ownership": manifest.ownership,
                    "dependencies": list(manifest.dependencies),
                    "permissions": list(manifest.permissions),
                    "resources": [{"id": resource.id, "kind": resource.kind,
                                   "required": resource.required}
                                  for resource in manifest.resources],
                    "concurrency": manifest.concurrency,
                    "primitive_type": manifest.primitive_type,
                    "presentation": dict(manifest.presentation),
                    "state": element.state,
                })
        return {
            "contract_version": "ofes.presentation/2.0",
            "kind": "ofes-workbench", "revision": self.coordinator.revision,
            "active_units": list(order), "units": units, "relations": relation_views,
            "topology": list(order), "can_execute": can_execute,
            "required_inputs": sorted({field for root in roots for field in
                self.coordinator.manifest(root).operation(self.operations[root]).inputs}),
            "execution": self.last_execution, "error": self.last_error,
            "data_sources": data_sources,
            "progress": list(self._progress) or [
                {"element_id": item["element_id"], "status": item["status"]}
                for item in (self.last_execution or {}).get("executions", [])],
            "transfers": (self.last_execution or {}).get("transfers", []),
            "degraded": any(not item.element.availability["available"] for item in self.elements.values()),
            "catalog": catalog,
            "workspace": {"path": str(self.workspace_root() if callable(self.workspace_root)
                                         else self.workspace_root or "")},
            "knowledge_scope": knowledge_scope,
            "save": self.last_save,
            "actions": ["execute", "suggest_relations", "authorize_relation",
                        "suspend_relation", "resume_relation", "dissolve_relation",
                        "pause_relation", "release_relation", "recover_relation",
                        "preview_save", "save_document"],
        }

    def action(self, action: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
        payload = dict(payload or {})
        try:
            if action == "execute":
                self._execute(payload)
            elif action == "register_document_writer":
                writer = document_writer_element(self.ai_service)
                self.register_element(WorkbenchElement(writer, PresentationManifest(
                    writer.manifest.id, "Document Writer", "document.preview", (),
                    (OutputView("document", "AI-assisted report preview", "object", "json"),),
                    description="Uses the configured AI to polish the evidence brief; citation markers are checked and saving remains separately confirmed.",
                )), "document.preview")
            elif action == "suggest_relations":
                target = str(payload.get("target_element") or "") or None
                # Suggestions are scoped to the elements rendered by this
                # workbench, even when the coordinator is shared application-wide.
                for suggestion in self.coordinator.relationship_suggestions(target_element=target):
                    if suggestion["source_element"] not in self.elements or suggestion["target_element"] not in self.elements:
                        continue
                    self.coordinator.propose_relation(RelationSpec(
                        suggestion["source_element"], suggestion["source_operation"],
                        suggestion["target_element"], suggestion["target_operation"],
                        suggestion["field_map"], "capability-match",
                    ), created_by="ofes-capability-matcher")
            elif action == "authorize_relation":
                relation_id = str(payload["relation_id"])
                self.coordinator.validate_relation(relation_id, actor="local-user")
                relation = next((item for item in self.coordinator.relations(include_dissolved=True)
                                 if item.id == relation_id), None)
                if relation is None:
                    raise KeyError(f"relation_not_found:{relation_id}")
                self.coordinator.authorize_relation(
                    relation_id, authorized_by="local-user",
                    permissions=relation.required_permissions)
                self.coordinator.activate_relation(relation_id, authorized=True)
            elif action == "suspend_relation":
                self.coordinator.suspend_relation(str(payload["relation_id"]))
            elif action == "pause_relation":
                self.coordinator.pause_relation(str(payload["relation_id"]), actor="local-user")
            elif action == "resume_relation":
                self.coordinator.resume_relation(str(payload["relation_id"]),
                                                 authorized=payload.get("authorized") is True)
            elif action == "dissolve_relation":
                self.coordinator.dissolve_relation(str(payload["relation_id"]))
            elif action == "release_relation":
                self.coordinator.release_relation(str(payload["relation_id"]), actor="local-user")
            elif action == "recover_relation":
                self.coordinator.recover_relation(
                    str(payload["relation_id"]), authorized=payload.get("authorized") is True)
            elif action == "save_document":
                self._save_document(payload)
            elif action == "preview_save":
                self._preview_save(payload)
            else:
                raise ValueError(f"ofes_action_not_supported:{action}")
            self.last_error = None
        except Exception as exc:
            detail = exc.execution.to_dict() if isinstance(exc, CompositionExecutionError) else None
            if detail is not None:
                # Preserve the failed execution trace so the UI can show the
                # exact failing node and provider-level cause, not only the
                # generic composition wrapper.
                self.last_execution = detail
            self.last_error = {
                "type": type(exc).__name__,
                "message": str(exc),
                "detail": detail,
                "cause": (detail or {}).get("error", {}).get("message") if detail else str(exc),
            }
        return self.present()

    def _execute(self, payload: Mapping[str, Any]) -> None:
        _order, roots, can_execute = self._graph()
        if not can_execute:
            raise RuntimeError("composition_inputs_or_resources_unavailable")
        scope = self._knowledge_scope_state()
        if not scope["available"]:
            raise RuntimeError(str(scope.get("code") or "knowledge_scope_unavailable"))
        initial = {}
        for root in roots:
            contract = self.coordinator.manifest(root).operation(self.operations[root])
            missing = set(contract.inputs) - set(payload)
            if missing:
                raise ValueError("input_missing_fields:" + ",".join(sorted(missing)))
            initial[root] = {field: payload[field] for field in contract.inputs}
        with self._state_lock:
            self._progress = []

        def progress(item):
            with self._state_lock:
                current = {entry["element_id"]: entry for entry in self._progress}
                current[str(item["element_id"])] = dict(item)
                self._progress = [current[key] for key in self.operations if key in current]

        result = self.engine.execute(self.operations, initial,
                                     context=InvocationContext(
                                         frozenset({"knowledge.read"}), "ofes-workbench"),
                                     progress=progress)
        self.last_execution = result.to_dict()

    def _preview_save(self, payload: Mapping[str, Any]) -> None:
        if self.file_service is None:
            raise RuntimeError("file_service_unavailable")
        root, target = workspace_target(self.workspace_root, str(payload["path"]))
        signature_reader = getattr(self.file_service, "file_signature", None)
        signature = (signature_reader(str(target)) if callable(signature_reader)
                     else {"ok": True, "exists": target.exists(), "path": str(target)})
        self.last_save = {
            "preview": True, "saved": False, "path": str(target),
            "workspace": str(root), "exists": bool(signature.get("exists")),
            "requiresOverwriteConfirmation": bool(signature.get("exists")),
        }

    def _save_document(self, payload: Mapping[str, Any]) -> None:
        if payload.get("confirmed") is not True:
            raise PermissionError("document_save_requires_user_confirmation")
        if self.storage is None:
            raise RuntimeError("file_service_unavailable")
        self._preview_save(payload)
        if self.last_save.get("exists") and payload.get("overwrite") is not True:
            raise PermissionError("document_overwrite_requires_user_confirmation")
        outputs = (self.last_execution or {}).get("outputs", {})
        writer_output = outputs.get("unit.document-writer", {})
        writer_document = writer_output.get("document") if isinstance(writer_output, dict) else None
        markdown = (writer_document.get("markdown")
                    if isinstance(writer_document, dict) and isinstance(writer_document.get("markdown"), str)
                    else None)
        if markdown is None:
            markdown = next((value["markdown"] for value in outputs.values()
                             if isinstance(value, dict) and isinstance(value.get("markdown"), str)), None)
        if markdown is None:
            raise RuntimeError("document_preview_unavailable")
        saved = self.storage.invoke("storage.write_markdown", {
            "path": str(payload["path"]), "content": markdown,
        }, InvocationContext(frozenset({"workspace.write"}), "confirmed-save"))
        self.last_save = {**(self.last_save or {}), **saved, "preview": False, "saved": True}


def build_real_workbench(rag_bridge, ai_service, file_service=None, *,
                         workspace_root: str | None = None, runtime=None,
                         require_user_authorization: bool = False) -> AutonomousWorkbenchService:
    knowledge = real_knowledge_element(rag_bridge)
    analysis = real_ai_analysis_element(ai_service)
    summary = knowledge_summary_element()
    items = (
        WorkbenchElement(knowledge, PresentationManifest(
            knowledge.manifest.id, "资料发现", "knowledge.search",
            (InputField("topic", "研究目标 / 要解决的问题", "string", placeholder="例如：梳理项目进展、主要风险及待决策事项"),),
            (OutputView("research", "检索到的资料", "object", "json"),),
            description="只读检索当前 Weavien 知识索引，不修改原始资料。",
        )),
        WorkbenchElement(analysis, PresentationManifest(
            analysis.manifest.id, "证据分析", "analysis.run", (),
            (OutputView("analysis", "结构化分析", "object", "json"),),
            description="使用当前配置的 AI；事实必须有有效来源，推断单独标记。",
        )),
        WorkbenchElement(summary, PresentationManifest(
            summary.manifest.id, "报告整理", "summary.create", (),
            (OutputView("markdown", "报告 Markdown 预览", "string", "markdown"),),
            description="整合事实、推断、观点关系、待核实问题与来源；仅生成预览。",
        )),
    )
    coordinator = runtime.coordinator if runtime is not None else OFESCoordinator()
    endpoints = runtime.endpoints if runtime is not None else LocalEndpointDirectory()
    operations = {
        knowledge.manifest.id: "knowledge.search",
        analysis.manifest.id: "analysis.run",
        summary.manifest.id: "summary.create",
    }
    for item in items:
        coordinator.register(item.element.manifest)
        endpoints.attach(item.element)
        if runtime is not None:
            runtime.registry.register(item.element)
            if runtime.capabilities is not None:
                runtime.capabilities.register(item.element.manifest.id, item.element.manifest,
                    metadata={"transport": "local", "lifecycle": "runtime-managed"})
    for target in (analysis.manifest.id, summary.manifest.id):
        suggestion = coordinator.relationship_suggestions(target_element=target)[0]
        relation = coordinator.propose_relation(RelationSpec(
            suggestion["source_element"], suggestion["source_operation"],
            suggestion["target_element"], suggestion["target_operation"],
            suggestion["field_map"], "capability-match",
        ), created_by="ofes-capability-matcher")
        if not require_user_authorization:
            coordinator.establish_relation(
                relation.id, authorized_by="local-user",
                permissions=relation.required_permissions)
    scoped_coordinator = _ScopedCoordinator(coordinator, operations.keys())
    return AutonomousWorkbenchService(
        items, scoped_coordinator, endpoints, operations,
        file_service=file_service, workspace_root=workspace_root,
        registry=runtime.registry if runtime is not None else None,
        capabilities=runtime.capabilities if runtime is not None else None,
        ai_service=ai_service, knowledge_bridge=rag_bridge,
    )
