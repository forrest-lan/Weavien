"""Safe declarative presentation contracts for OFES functional elements."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .contracts import ElementManifest

CONTROL_TYPES = {"text", "textarea", "number", "checkbox", "select", "button"}
OUTPUT_TYPES = {"text", "markdown", "source-list", "table", "status", "json"}
LAYOUT_TYPES = {"panel", "stack", "row", "tabs", "group"}

@dataclass(frozen=True, slots=True)
class InputField:
    id: str
    label: str
    value_type: str
    control: str = "text"
    required: bool = True
    placeholder: str = ""
    options: tuple[str, ...] = ()
    def __post_init__(self):
        if not self.id or not self.label: raise ValueError("presentation_input_id_and_label_required")
        if self.control not in CONTROL_TYPES: raise ValueError(f"presentation_control_not_allowed:{self.control}")
        if self.value_type not in {"string", "number", "integer", "boolean"}: raise ValueError("presentation_input_type_not_allowed")
        if self.control == "select" and not self.options: raise ValueError("presentation_select_requires_options")
        if self.control != "select" and self.options: raise ValueError("presentation_options_only_valid_for_select")

@dataclass(frozen=True, slots=True)
class OutputView:
    id: str
    label: str
    value_type: str
    view: str = "text"
    def __post_init__(self):
        if not self.id or not self.label: raise ValueError("presentation_output_id_and_label_required")
        if self.value_type not in {"string", "number", "integer", "boolean", "object", "array", "any"}: raise ValueError("presentation_output_type_invalid")
        if self.view not in OUTPUT_TYPES: raise ValueError(f"presentation_output_view_not_allowed:{self.view}")

@dataclass(frozen=True, slots=True)
class PresentationManifest:
    element_id: str
    title: str
    operation_id: str
    inputs: tuple[InputField, ...] = ()
    outputs: tuple[OutputView, ...] = ()
    layout: str = "panel"
    description: str = ""
    def validate_against(self, manifest: ElementManifest) -> None:
        if self.element_id != manifest.id: raise ValueError("presentation_element_identity_mismatch")
        if self.layout not in LAYOUT_TYPES: raise ValueError(f"presentation_layout_not_allowed:{self.layout}")
        operation = manifest.operation(self.operation_id)
        ins, outs = [x.id for x in self.inputs], [x.id for x in self.outputs]
        if len(ins) != len(set(ins)) or len(outs) != len(set(outs)): raise ValueError("presentation_field_ids_must_be_unique")
        for item in self.inputs:
            if item.id not in operation.inputs or operation.inputs[item.id] != item.value_type: raise ValueError(f"presentation_input_contract_mismatch:{item.id}")
        for item in self.outputs:
            if item.id not in operation.outputs or operation.outputs[item.id] != item.value_type: raise ValueError(f"presentation_output_contract_mismatch:{item.id}")

class DynamicUIRenderer:
    """Build a declarative view tree; never evaluates provider-supplied code."""
    def render_element(self, manifest: ElementManifest, presentation: PresentationManifest) -> dict[str, Any]:
        presentation.validate_against(manifest)
        return {"kind":"element", "element_id":manifest.id, "title":presentation.title,
            "description":presentation.description, "layout":presentation.layout,
            "operation_id":presentation.operation_id,
            "inputs":[{"id":x.id,"label":x.label,"type":x.control,"value_type":x.value_type,
                       "required":x.required,"placeholder":x.placeholder,"options":list(x.options)} for x in presentation.inputs],
            "outputs":[{"id":x.id,"label":x.label,"type":x.view,"value_type":x.value_type} for x in presentation.outputs]}
    def render_relationship(self, manifests: Mapping[str, ElementManifest], presentations: Mapping[str, PresentationManifest], active_element_ids: set[str]) -> dict[str, Any]:
        children=[]
        for element_id in sorted(active_element_ids):
            if element_id in manifests and element_id in presentations:
                children.append(self.render_element(manifests[element_id], presentations[element_id]))
        return {"kind":"workspace", "children":children}

    def render_composition(self, manifests: Mapping[str, ElementManifest],
                           presentations: Mapping[str, PresentationManifest],
                           relations, *, title: str = "组合工作台") -> dict[str, Any]:
        """Render a workspace from active relation topology, not a fixed page layout."""
        active = [r for r in relations if getattr(r.state, "value", r.state) == "active"]
        element_ids = {r.spec.source_element for r in active} | {r.spec.target_element for r in active}
        nodes = []
        for element_id in sorted(element_ids):
            if element_id in manifests and element_id in presentations:
                nodes.append(self.render_element(manifests[element_id], presentations[element_id]))
        node_ids = {node["element_id"] for node in nodes}
        edges = []
        for relation in active:
            spec = relation.spec
            if spec.source_element in node_ids and spec.target_element in node_ids:
                edges.append({
                    "id": relation.id,
                    "source": spec.source_element,
                    "source_operation": spec.source_operation,
                    "target": spec.target_element,
                    "target_operation": spec.target_operation,
                    "field_map": [{"target": target, "source": source}
                                  for target, source in spec.field_map],
                    "purpose": spec.purpose,
                })
        return {"kind": "composition", "title": title, "children": nodes, "relations": edges}
