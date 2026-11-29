from __future__ import annotations

from weavien.contracts import PluginCapability, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin
from .parser import OrgStructureParser

"""Optional Org parser contribution using the existing PluginRuntime."""

def build_org_plugin() -> Plugin:
    return Plugin(
        manifest=PluginManifest(
            id='weavien.org', version='0.1.0', name='Weavien Org (PoC)',
            type=PluginType.LANGUAGE, capabilities=(PluginCapability.STRUCTURE,),
        ),
        activate=lambda _context: None,
        format_parsers=(('org', OrgStructureParser()),),
    )

__all__ = ['OrgStructureParser', 'build_org_plugin']
