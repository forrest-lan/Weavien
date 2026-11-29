"""Adapters from the existing PluginRuntime into OFES.

PluginRuntime remains the sole install/activation/lifecycle authority.  These
elements only expose declared contributions through that public runtime.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .contracts import ElementManifest, OperationContract, ResourceRequirement
from .element import FunctionalElement


_KINDS = ("commands", "panels", "renderers", "services", "integrations", "tools")


def plugin_element_id(plugin_id: str) -> str:
    return f"plugin.{plugin_id}"


def _safe_descriptor(value: Any) -> Any:
    """Describe a contribution without exporting handlers or mutable objects."""
    if isinstance(value, Mapping):
        return {
            str(key): ("<callable>" if callable(item) else _safe_descriptor(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_safe_descriptor(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return {"type": type(value).__name__}


def plugin_runtime_element(plugin_runtime, plugin_manifest) -> FunctionalElement:
    plugin_id = plugin_manifest.id
    contributions = plugin_manifest.contributes
    contribution_ids = {
        kind: tuple(getattr(contributions, kind)) for kind in _KINDS
    }

    def status(_payload):
        return {"status": plugin_runtime.status(plugin_id)}

    def invoke_command(payload):
        command_id = str(payload["command_id"])
        if command_id not in contribution_ids["commands"]:
            raise ValueError(f"plugin_command_not_owned:{command_id}")
        arguments = dict(payload["arguments"])
        positional = arguments.pop("__args__", [])
        keywords = arguments.pop("__kwargs__", arguments)
        if not isinstance(positional, list) or not isinstance(keywords, dict):
            raise TypeError("plugin_command_arguments_invalid")
        return {"result": plugin_runtime.run_command(command_id, *positional, **keywords)}

    def describe_contribution(payload):
        kind, contribution_id = str(payload["kind"]), str(payload["contribution_id"])
        if kind not in _KINDS or contribution_id not in contribution_ids[kind]:
            raise ValueError(f"plugin_contribution_not_owned:{kind}:{contribution_id}")
        value = plugin_runtime.contribution(kind, contribution_id)
        return {"descriptor": _safe_descriptor(value)}

    operations = [
        OperationContract("plugin.status", {}, {"status": "object"}),
        OperationContract(
            "plugin.contribution.describe",
            {"kind": "string", "contribution_id": "string"},
            {"descriptor": "any"},
        ),
    ]
    handlers = {
        "plugin.status": status,
        "plugin.contribution.describe": describe_contribution,
    }
    if contribution_ids["commands"]:
        operations.append(OperationContract(
            "plugin.command.invoke",
            {"command_id": "string", "arguments": "object"},
            {"result": "any"},
            permissions=tuple(plugin_manifest.permissions),
            side_effects=True,
        ))
        handlers["plugin.command.invoke"] = invoke_command

    panel_ids = contribution_ids["panels"]
    renderer_ids = contribution_ids["renderers"]
    resources = tuple(
        ResourceRequirement(f"{kind}:{item}", f"plugin-{kind[:-1]}", required=False,
                            description=item)
        for kind in _KINDS for item in contribution_ids[kind]
    )
    manifest = ElementManifest(
        id=plugin_element_id(plugin_id),
        version=plugin_manifest.version,
        name=plugin_manifest.name,
        operations=tuple(operations),
        capabilities=tuple(sorted({
            f"plugin.{plugin_manifest.type}",
            *(item for values in contribution_ids.values() for item in values),
        })),
        resources=resources,
        ownership=f"PluginRuntime:{plugin_id}",
        dependencies=tuple(plugin_element_id(item) for item in plugin_manifest.requires),
        state_contract={"authority": "PluginRuntime", "states": "installed,running,disposed"},
        presentation={"panels": list(panel_ids), "renderers": list(renderer_ids)},
        concurrency="serialized",
        primitive_type="plugin-adapter",
    )
    return FunctionalElement(
        manifest, handlers,
        availability_probe=lambda: {
            "available": plugin_runtime.state(plugin_id) == "running",
            "state": plugin_runtime.state(plugin_id),
            "reason": "" if plugin_runtime.state(plugin_id) == "running" else "plugin_not_running",
        },
        provider={"kind": "plugin-runtime", "plugin_id": plugin_id},
    )


def register_plugin_runtime_elements(ofes_runtime, plugin_runtime) -> tuple[FunctionalElement, ...]:
    """Register each installed plugin exactly once without changing its lifecycle."""
    registered = []
    existing = set(ofes_runtime.registry.element_ids)
    for plugin_manifest in plugin_runtime.manifests():
        element_id = plugin_element_id(plugin_manifest.id)
        if element_id in existing:
            current = ofes_runtime.registry.get(element_id)
            if current.manifest.ownership != f"PluginRuntime:{plugin_manifest.id}":
                raise ValueError(f"element_registration_conflict:{element_id}")
            registered.append(current)
            continue
        element = plugin_runtime_element(plugin_runtime, plugin_manifest)
        ofes_runtime.coordinator.register(element.manifest)
        try:
            ofes_runtime.endpoints.attach(element)
            ofes_runtime.registry.register(element)
            if ofes_runtime.capabilities is not None:
                ofes_runtime.capabilities.register(
                    element.manifest.id, element.manifest,
                    metadata={"transport": "plugin-runtime", "lifecycle": "PluginRuntime"},
                )
        except Exception:
            try:
                ofes_runtime.endpoints.detach(element.manifest.id)
            except KeyError:
                pass
            try:
                ofes_runtime.registry.unregister(element.manifest.id)
            except KeyError:
                pass
            try:
                ofes_runtime.coordinator.unregister(element.manifest.id)
            except KeyError:
                pass
            raise
        existing.add(element_id)
        registered.append(element)
    return tuple(registered)
