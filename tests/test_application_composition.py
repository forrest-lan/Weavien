"""Exercise the actual application composition root, not just plugin units."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_build_application_headless_startup(tmp_path):
    root = Path(__file__).resolve().parents[1]
    code = (
        "from pathlib import Path\n"
        "import app\n"
        f"app.USER_DATA = Path({str(tmp_path)!r})\n"
        "store, registry, api, resources = app.build_application()\n"
        "assert registry.format_ids() == ('markdown', 'org')\n"
        "md = api.invoke('document_open_text', ['# Markdown', 'notes.md'])['snapshot']\n"
        "md_view = api.invoke('presentation_get', [md['revision'], md['documentId']])\n"
        "assert md_view['presentation']['items'][0]['renderer'] == 'heading'\n"
        "org = api.invoke('document_open_text', ['* Org', 'notes.org'])['snapshot']\n"
        "org_view = api.invoke('presentation_get', [org['revision'], org['documentId']])\n"
        "assert org_view['presentation']['items'][0]['renderer'] == 'heading'\n"
        "assert api is not None and resources is not None\n"
        "plugins = api.invoke('product_plugin_status', [])['plugins']\n"
        "assert any(item['id'] == 'weavien.rag-knowledge' for item in plugins)\n"
        "assert any(item['id'] == 'weavien.daily-workbench' and item['state'] == 'running' for item in plugins)\n"
        "panels = api.invoke('product_shell_snapshot', [])['contributions']['panels']\n"
        "assert any(item['id'] == 'daily.workbench' and item['owner'] == 'weavien.daily-workbench' for item in panels)\n"
        "assert api.ofes_runtime is None\n"
        "assert app._RUNTIME_BRIDGE.ofes_presentation()['error'] == 'ofes_runtime_unavailable'\n"
        "assert app._RUNTIME_BRIDGE.capability_discover()['error'] == 'capability_gateway_unavailable'\n"
        "api.close()\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=root,
        capture_output=True, text=True, timeout=40,
    )
    assert result.returncode == 0, result.stdout + result.stderr
