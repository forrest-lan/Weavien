import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from runtime.host import HostRuntime
from runtime.settings import DEFAULT_SETTINGS, SettingsStore
from verify_windows_bundle import RESOURCE_FILES


def test_daily_state_has_a_registered_settings_default():
    assert DEFAULT_SETTINGS["dailyWorkbench"] == {
        "version": 2,
        "showOnLaunch": True,
        "days": {},
        "taskState": {},
    }


def test_daily_state_round_trips_through_the_existing_settings_store(tmp_path):
    payload = {
        "version": 2,
        "showOnLaunch": False,
        "days": {
            "2026-11-04": {
                "intention": "完成报告初稿",
                "plan": "一、今天最重要的方向\n- 完成报告初稿",
                "updatedAt": "2026-11-04T08:00:00.000Z",
            }
        },
        "taskState": {"c:/notes/a.md\u0000校对数字": {"postponedUntil": "2026-11-05"}},
    }
    store = SettingsStore(tmp_path / "settings.json")
    store.set("dailyWorkbench", payload)
    reloaded = SettingsStore(tmp_path / "settings.json")
    assert reloaded.get("dailyWorkbench") == payload
    assert reloaded.get("appearance.theme") == "light"


def test_fresh_user_data_exposes_default_daily_state(tmp_path):
    runtime = HostRuntime(tmp_path / "Weavien")
    assert runtime.settings.get("dailyWorkbench") == DEFAULT_SETTINGS["dailyWorkbench"]


def test_daily_panel_wiring_reuses_existing_editor_and_runtime_interfaces():
    main = (ROOT / "js" / "main.js").read_text(encoding="utf-8")
    module = (ROOT / "js" / "daily" / "daily_workbench.js").read_text(encoding="utf-8")
    assert 'from "./plugins/daily_workbench_plugin.js"' in main
    assert "root: document.querySelector('#daily-workbench')" in main
    assert "openDocument: path => openDocument(editor, protocol, tempViewManager, runtime, path)" in main
    assert "DAILY_INTENTIONS" not in main
    assert 'setupDailyWorkbench' not in main
    assert 'dailyWorkbenchHandle.sync(contributions.panels || [])' in main
    assert 'dailyWorkbenchHandle?.dispose()' in main
    assert 'dispose,' in module
    # Facts come from existing side-effect-free reads, never a second index or a write path.
    for method in ("read_markdown_text", "workspace_snapshot", "settings_get", "settings_set"):
        assert f"'{method}'" in module
    for forbidden in ("save_markdown", "applyChanges", "applyMutations"):
        assert forbidden not in module
    assert "runtime.call('open_markdown'" not in module
    assert "dailyWorkbench" in module


def test_every_panel_element_referenced_by_the_module_exists_in_index_html():
    module = (ROOT / "js" / "daily" / "daily_workbench.js").read_text(encoding="utf-8")
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    ids = set(re.findall(r"byId\('([^']+)'\)", module))
    ids.update(re.findall(r"getElementById\('([^']+)'\)", module))
    assert ids, "daily module declares no element ids"
    missing = sorted(element for element in ids if f'id="{element}"' not in html)
    assert missing == []


def test_daily_panel_styles_are_shipped():
    css = (ROOT / "css" / "daily_workbench.css").read_text(encoding="utf-8")
    for selector in (".daily-source-quote", ".daily-task-actions", ".daily-hidden-row", ".daily-plan-card"):
        assert selector in css
    assert (ROOT / "index.html").read_text(encoding="utf-8").count("daily_workbench.css") == 1


def test_daily_module_is_collected_for_the_windows_bundle():
    assert "js/daily/daily_workbench.js" in RESOURCE_FILES


def test_menu_open_uses_warm_cache_and_has_no_entrance_delay():
    root = Path(__file__).resolve().parents[1]
    main = (root / 'js' / 'main.js').read_text(encoding='utf-8')
    popup = (root / 'js' / 'shell' / 'menu_popup.js').read_text(encoding='utf-8')
    css = (root / 'css' / 'shell.css').read_text(encoding='utf-8')
    workbench_css = (root / 'css' / 'theme_visuals.css').read_text(encoding='utf-8')
    assert 'refreshPluginStatusCache' in main
    assert 'void refreshPluginStatusCache();' in main
    assert 'cachedManageablePlugins' in main
    assert 'pluginsBeingToggled' in main
    assert 'disabled: pluginsBeingToggled.has(plugin.id)' in main
    assert '.finally(async () =>' in main
    assert 'popup.style.visibility = "hidden"' in popup
    assert 'popup.style.visibility = ""' in popup
    assert 'animation: none;' in css
    assert '#app-menu .menu-item > button { border-radius:var(--wv-radius-xs); transition: none; }' in workbench_css
    click_path = main.split('document.querySelectorAll("#app-menu [data-menu]")', 1)[1].split('document.addEventListener("click"', 1)[0]
    assert 'runtime.call(' not in click_path
    assert 'official: () =>' in main
    assert 'file:recentChanged' in main
    assert 'if (!cachedManageablePlugins) void refreshPluginStatusCache();' not in main
