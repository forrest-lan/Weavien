"""Stable branch: legacy OFES UI is retained as research source, not mounted."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_stable_shell_exposes_daily_and_ai_but_not_ofes():
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    assert 'id="open-daily-workbench"' in html
    assert 'id="open-ai-assistant"' in html
    assert 'id="daily-workbench"' in html
    for marker in ('id="open-ofes-observer"', 'id="ofes-workspace"', 'id="close-ofes-workspace"'):
        assert marker not in html


def test_stable_main_does_not_initialize_ofes_workspace():
    js = (ROOT / 'js/main.js').read_text(encoding='utf-8')
    assert 'createOFESWorkspace' not in js
    assert 'createAIDialog' in js
    assert 'dailyWorkbenchHandle' in js


def test_ofes_research_sources_remain_available():
    assert (ROOT / 'js/ofes/ofes_workspace.js').is_file()
    assert (ROOT / 'weavien/ofes/coordinator.py').is_file()
    assert (ROOT / 'weavien/ofes/real_capabilities.py').is_file()


def test_native_shell_does_not_launch_secondary_observer_window():
    src = (ROOT / 'hosts/native_shell_api.py').read_text(encoding='utf-8')
    assert 'def open_ofes_observer_window' not in src
