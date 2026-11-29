from __future__ import annotations

import pytest

from weavien.core.kernel import WeavienKernel
from weavien.core.workspace import DocumentWorkspace
from weavien.product_plugins.daily_workbench import (
    PANEL_ID,
    PLUGIN_ID,
    build_daily_workbench_plugin,
)


def runtime(tmp_path):
    kernel = WeavienKernel(
        DocumentWorkspace(""),
        plugin_settings_path=tmp_path / "plugin-settings.json",
    )
    return kernel.plugins


def test_daily_manifest_declares_one_builtin_workbench_panel():
    plugin = build_daily_workbench_plugin()

    assert plugin.manifest.id == PLUGIN_ID
    assert plugin.manifest.contributes.panels == (PANEL_ID,)
    assert plugin.manifest.permissions == ("panel.register",)
    assert plugin.user_toggleable is True


def test_daily_plugin_registers_deactivates_reactivates_and_disposes(tmp_path):
    plugins = runtime(tmp_path)
    plugin = build_daily_workbench_plugin()
    plugins.install(plugin, grants=plugin.manifest.permissions)

    assert plugins.state(PLUGIN_ID) == "installed"
    plugins.activate(PLUGIN_ID)
    assert plugins.state(PLUGIN_ID) == "running"
    assert plugins.contributions("panels") == {PANEL_ID: PLUGIN_ID}
    assert plugins.contribution("panels", PANEL_ID) == {
        "surface": "workbench",
        "module": PANEL_ID,
        "title": "每日工作启动台",
    }

    assert plugins.deactivate(PLUGIN_ID) == []
    assert plugins.state(PLUGIN_ID) == "installed"
    assert plugins.contributions("panels") == {}

    plugins.activate(PLUGIN_ID)
    assert plugins.contributions("panels") == {PANEL_ID: PLUGIN_ID}
    assert plugins.dispose(PLUGIN_ID) == []
    assert plugins.state(PLUGIN_ID) == "disposed"
    assert plugins.contributions("panels") == {}


def test_daily_user_toggle_uses_runtime_state_and_persists_preference(tmp_path):
    plugins = runtime(tmp_path)
    plugin = build_daily_workbench_plugin()
    plugins.install(plugin, grants=plugin.manifest.permissions)
    plugins.activate(PLUGIN_ID)

    disabled = plugins.set_user_enabled(PLUGIN_ID, False)
    assert disabled["state"] == "installed"
    assert disabled["userEnabled"] is False
    assert plugins.contributions("panels") == {}

    enabled = plugins.set_user_enabled(PLUGIN_ID, True)
    assert enabled["state"] == "running"
    assert enabled["userEnabled"] is True
    assert plugins.contributions("panels") == {PANEL_ID: PLUGIN_ID}


def test_daily_panel_descriptor_is_detached_from_runtime_storage(tmp_path):
    plugins = runtime(tmp_path)
    plugin = build_daily_workbench_plugin()
    plugins.install(plugin, grants=plugin.manifest.permissions)
    plugins.activate(PLUGIN_ID)

    descriptor = plugins.contribution("panels", PANEL_ID)
    descriptor["title"] = "mutated"
    assert plugins.contribution("panels", PANEL_ID)["title"] == "每日工作启动台"


def test_disposed_daily_plugin_cannot_be_reactivated(tmp_path):
    plugins = runtime(tmp_path)
    plugin = build_daily_workbench_plugin()
    plugins.install(plugin, grants=plugin.manifest.permissions)
    plugins.activate(PLUGIN_ID)
    plugins.dispose(PLUGIN_ID)

    with pytest.raises(ValueError, match="disposed"):
        plugins.activate(PLUGIN_ID)
