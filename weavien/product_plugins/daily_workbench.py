"""Daily Workbench product-plugin declaration.

The existing browser controller remains a Shell implementation.  This plugin
owns its identity and lifecycle through the one PluginRuntime and publishes a
detached descriptor that the trusted Shell maps to that built-in controller.
"""
from __future__ import annotations

from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin


PLUGIN_ID = "weavien.daily-workbench"
PANEL_ID = "daily.workbench"


def build_daily_workbench_plugin() -> Plugin:
    def activate(context):
        context.register_panel(PANEL_ID, {
            "surface": "workbench",
            "module": PANEL_ID,
            "title": "每日工作启动台",
        })

    return Plugin(
        PluginManifest(
            id=PLUGIN_ID,
            version="1.0.0",
            name="每日工作启动台",
            type=PluginType.UI,
            contributes=PluginContributions(panels=(PANEL_ID,)),
            permissions=("panel.register",),
        ),
        activate,
        user_toggleable=True,
    )
