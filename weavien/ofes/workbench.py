"""Python-owned OFES workbench state and deterministic v1.7 experiment."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .composition_engine import CompositionEngine, CompositionExecutionError
from .contracts import ElementManifest, InvocationContext, OperationContract
from .coordinator import LocalEndpointDirectory, OFESCoordinator, RelationSpec
from .element import FunctionalElement
from .nested import NestedCompositionElement
from .presentation import InputField, OutputView, PresentationManifest


@dataclass(slots=True)
class WorkbenchElement:
    element: FunctionalElement
    presentation: PresentationManifest


class OFESWorkbenchService:
    """Application service consumed by GUI hosts; all decisions remain in Python."""

    def __init__(self, elements: tuple[WorkbenchElement, ...], coordinator: OFESCoordinator,
                 endpoints: LocalEndpointDirectory, operations: Mapping[str, str]):
        self.elements = {item.element.manifest.id: item for item in elements}
        self.coordinator = coordinator
        self.endpoints = endpoints
        self.operations = dict(operations)
        self.engine = CompositionEngine(coordinator, endpoints)
        self.last_execution: dict[str, Any] | None = None
        self.last_error: dict[str, Any] | None = None
        self.nested: NestedCompositionElement | None = None
        self.outer_coordinator: OFESCoordinator | None = None
        self.outer_endpoints: LocalEndpointDirectory | None = None
        self.external_relation_id = ""

    def present(self) -> dict[str, Any]:
        relations = self.coordinator.relations(include_dissolved=True)
        active_ids = set(self.engine.topology()) if self.engine.active_relations() else set()
        units = []
        pipeline_complete = self._pipeline_complete() if active_ids else False
        execution_outputs = (self.last_execution or {}).get("outputs", {})
        for element_id, item in sorted(self.elements.items()):
            manifest, ui = item.element.manifest, item.presentation
            spec = {
                "kind": "element", "element_id": element_id, "title": ui.title,
                "description": ui.description, "layout": ui.layout,
                "operation_id": ui.operation_id,
                "inputs": [{"id": x.id, "label": x.label, "type": x.control,
                            "value_type": x.value_type, "required": x.required,
                            "placeholder": x.placeholder, "options": list(x.options)}
                           for x in ui.inputs],
                "outputs": [{"id": x.id, "label": x.label, "type": x.view,
                             "value_type": x.value_type} for x in ui.outputs],
                "status": item.element.state,
                "active": element_id in active_ids,
                "enabled": element_id == "unit.knowledge" and pipeline_complete,
                "values": execution_outputs.get(element_id, {}),
                "capabilities": list(manifest.declared_capabilities),
                "ownership": manifest.ownership,
                "dependencies": list(manifest.dependencies),
                "concurrency": manifest.concurrency,
            }
            units.append(spec)
        relation_views = [{
            "id": r.id, "source": r.spec.source_element,
            "source_operation": r.spec.source_operation,
            "target": r.spec.target_element, "target_operation": r.spec.target_operation,
            "field_map": [{"target": target, "source": source}
                          for target, source in r.spec.field_map],
            "purpose": r.spec.purpose, "state": r.state.value,
            "authorized": bool(r.authorized_by), "version": r.version,
            "history": [{"sequence": event.sequence, "state": event.state.value,
                         "action": event.action, "actor": event.actor,
                         "timestamp": event.timestamp} for event in r.history],
        } for r in relations]
        nested = self.nested.describe() if self.nested else None
        if nested and self.outer_coordinator:
            nested["external_relations"] = [{
                "id": r.id, "state": r.state.value,
                "source": r.spec.source_element, "target": r.spec.target_element,
            } for r in self.outer_coordinator.relations(include_dissolved=True)]
        return {
            "contract_version": "ofes.presentation/1.0",
            "kind": "ofes-workbench",
            "revision": self.coordinator.revision,
            "active_units": sorted(active_ids),
            "units": units,
            "relations": relation_views,
            "topology": list(self.engine.topology()) if active_ids else [],
            "can_execute": bool(active_ids) and pipeline_complete,
            "required_inputs": ["topic"],
            "execution": self.last_execution,
            "error": self.last_error,
            "nested_composition": nested,
            "actions": ["execute", "suspend_relation", "resume_relation",
                        "dissolve_relation", "wrap_composition", "connect_external",
                        "disconnect_external"],
        }

    def action(self, action: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
        payload = dict(payload or {})
        try:
            if action == "execute":
                self._execute(payload)
            elif action == "suspend_relation":
                self.coordinator.suspend_relation(str(payload["relation_id"]))
            elif action == "resume_relation":
                self.coordinator.resume_relation(str(payload["relation_id"]),
                                                 authorized=payload.get("authorized") is True)
            elif action == "dissolve_relation":
                self.coordinator.dissolve_relation(str(payload["relation_id"]))
            elif action == "wrap_composition":
                self._wrap()
            elif action == "connect_external":
                self._connect_external(authorized=payload.get("authorized") is True)
            elif action == "disconnect_external":
                if not self.outer_coordinator or not self.external_relation_id:
                    raise RuntimeError("external_relation_not_found")
                self.outer_coordinator.dissolve_relation(self.external_relation_id)
            else:
                raise ValueError(f"ofes_action_not_supported:{action}")
            self.last_error = None
        except Exception as exc:
            if isinstance(exc, CompositionExecutionError):
                detail = exc.execution.to_dict()
            else:
                detail = None
            self.last_error = {"type": type(exc).__name__, "message": str(exc), "detail": detail}
        return self.present()

    def _pipeline_complete(self) -> bool:
        order = self.engine.topology()
        return len(order) == len(self.elements) and all(
            left in order and right in order
            for left, right in (("unit.knowledge", "unit.analysis"),
                                ("unit.analysis", "unit.summary"))
        )

    def _execute(self, payload: Mapping[str, Any]) -> None:
        topic = payload.get("topic")
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("input_missing_fields:topic")
        result = self.engine.execute(self.operations,
                                     {"unit.knowledge": {"topic": topic.strip()}},
                                     context=InvocationContext(invocation_id="workbench"))
        self.last_execution = result.to_dict()

    def _wrap(self) -> None:
        if not self._pipeline_complete():
            raise RuntimeError("nested_composition_requires_complete_pipeline")
        self.nested = NestedCompositionElement(
            "composition.research", "Research Composition", self.engine, self.operations,
            {"topic": ("unit.knowledge", "topic")},
            {"summary": ("unit.summary", "summary")},
            operation_id="research.run",
        )

    def _connect_external(self, *, authorized: bool) -> None:
        if not self.nested:
            raise RuntimeError("nested_composition_not_created")
        publisher_manifest = ElementManifest(
            "unit.publisher", "1.0.0", "Publisher",
            (OperationContract("publish.render", {"summary": "string"},
                               {"publication": "string"}),),
        )
        publisher = FunctionalElement(publisher_manifest, {
            "publish.render": lambda p: {"publication": "Published: " + p["summary"]}
        })
        outer = OFESCoordinator()
        endpoints = LocalEndpointDirectory()
        for element in (self.nested, publisher):
            outer.register(element.manifest)
            endpoints.attach(element)
        proposed = outer.propose_relation(RelationSpec(
            self.nested.manifest.id, "research.run", publisher.manifest.id,
            "publish.render", (("summary", "summary"),), "publish-summary",
        ))
        if not authorized:
            self.outer_coordinator, self.outer_endpoints = outer, endpoints
            self.external_relation_id = proposed.id
            raise PermissionError("relation_activation_requires_authorization")
        outer.establish_relation(proposed.id, authorized_by="local-user")
        self.outer_coordinator, self.outer_endpoints = outer, endpoints
        self.external_relation_id = proposed.id


def build_deterministic_workbench() -> OFESWorkbenchService:
    """Three autonomous local elements used by the v1.7 end-to-end experiment."""
    knowledge_manifest = ElementManifest(
        "unit.knowledge", "1.0.0", "Knowledge",
        (OperationContract("knowledge.search", {"topic": "string"}, {"sources": "array"}),),
        capabilities=("knowledge.search",),
    )
    analysis_manifest = ElementManifest(
        "unit.analysis", "1.0.0", "AI Analysis",
        (OperationContract("analysis.run", {"sources": "array"}, {"insight": "string"}),),
        capabilities=("analysis.run",),
    )
    summary_manifest = ElementManifest(
        "unit.summary", "1.0.0", "Knowledge Summary",
        (OperationContract("summary.create", {"insight": "string"}, {"summary": "string"}),),
        capabilities=("summary.create",),
    )
    knowledge = FunctionalElement(knowledge_manifest, {
        "knowledge.search": lambda p: {"sources": [
            {"title": f"{p['topic']} / architecture", "kind": "local-fixture"},
            {"title": f"{p['topic']} / relationships", "kind": "local-fixture"},
        ]}
    })
    analysis = FunctionalElement(analysis_manifest, {
        "analysis.run": lambda p: {"insight": f"Deterministic analysis of {len(p['sources'])} sources"}
    })
    summary = FunctionalElement(summary_manifest, {
        "summary.create": lambda p: {"summary": "Summary: " + p["insight"]}
    })
    items = (
        WorkbenchElement(knowledge, PresentationManifest(
            knowledge_manifest.id, "Knowledge", "knowledge.search",
            (InputField("topic", "Research topic", "string", placeholder="Topic"),),
            (OutputView("sources", "Sources", "array", "source-list"),))),
        WorkbenchElement(analysis, PresentationManifest(
            analysis_manifest.id, "AI Analysis", "analysis.run", (),
            (OutputView("insight", "Insight", "string", "text"),))),
        WorkbenchElement(summary, PresentationManifest(
            summary_manifest.id, "Knowledge Summary", "summary.create", (),
            (OutputView("summary", "Summary", "string", "markdown"),))),
    )
    coordinator, endpoints = OFESCoordinator(), LocalEndpointDirectory()
    for item in items:
        coordinator.register(item.element.manifest)
        endpoints.attach(item.element)
    discovered_specs = []
    for source_id, source_operation, expected_target, purpose in (
        (knowledge_manifest.id, "knowledge.search", analysis_manifest.id, "research"),
        (analysis_manifest.id, "analysis.run", summary_manifest.id, "summarize"),
    ):
        match = next(item for item in coordinator.compatible_targets(source_id, source_operation)
                     if item["element_id"] == expected_target)
        discovered_specs.append(RelationSpec(
            source_id, source_operation, match["element_id"], match["operation_id"],
            match["field_map"], purpose,
        ))
    for spec in discovered_specs:
        relation = coordinator.propose_relation(spec, created_by="ofes-lab")
        coordinator.establish_relation(relation.id, authorized_by="local-user")
    return OFESWorkbenchService(items, coordinator, endpoints, {
        knowledge_manifest.id: "knowledge.search",
        analysis_manifest.id: "analysis.run",
        summary_manifest.id: "summary.create",
    })
