import ast
from pathlib import Path

import pytest

from weavien.contracts import (
    CommitRequest,
    PluginContributions,
    PluginManifest,
    PluginType,
    Mutation,
    MutationKind,
    TextRange,
)
from weavien.core.kernel import WeavienKernel
from weavien.core.plugin_runtime import Plugin
from weavien.core.recovery import WorkspaceRecovery, restore_workspace
from weavien.core.workspace import DocumentWorkspace
from weavien.extensions.markdown import build_markdown_plugin


def runtime(text="# Title"):
    workspace = DocumentWorkspace(text)
    kernel = WeavienKernel(workspace)
    return workspace, kernel.plugins


def test_headless_source_commit_save_and_recovery(tmp_path):
    workspace, _plugins = runtime("alpha")
    mutation = Mutation(MutationKind.REPLACE, TextRange(0, 5), "beta")
    workspace.commit(CommitRequest("main", 0, (mutation,), origin="test"))
    target = tmp_path / "workspace-recovery.json"
    WorkspaceRecovery(workspace, target).checkpoint()
    restored = restore_workspace(target)
    assert restored.snapshot("main").text == "beta"
    assert "beta" in target.read_text(encoding="utf-8")


def test_one_runtime_owns_markdown_plugin_lifecycle():
    _workspace, plugins = runtime()
    plugin = build_markdown_plugin()
    plugins.install(plugin)
    assert plugins.state(plugin.manifest.id) == "installed"
    plugins.activate(plugin.manifest.id)
    assert plugins.content.require_format_parser("markdown") is plugin.format_parsers[0][1]
    assert plugin.manifest in plugins.manifests()
    assert plugins.deactivate(plugin.manifest.id) == []
    with pytest.raises(LookupError, match="markdown"):
        plugins.content.require_format_parser("markdown")
    plugins.activate(plugin.manifest.id)
    assert plugins.dispose(plugin.manifest.id) == []
    assert plugins.state(plugin.manifest.id) == "disposed"


def test_minimal_command_and_panel_plugin_needs_no_shell_branch():
    _workspace, plugins = runtime()
    manifest = PluginManifest(
        id="test.independent",
        version="1.0.0",
        name="Independent",
        type=PluginType.UI,
        contributes=PluginContributions(commands=("test.hello",), panels=("test.panel",)),
        permissions=("command.register", "panel.register"),
    )

    def activate(context):
        context.register_command("test.hello", lambda: "hello")
        context.register_panel("test.panel", {"surface": "dock", "title": "Test"})

    plugin = Plugin(manifest, activate, user_toggleable=True)
    plugins.install(plugin, grants=manifest.permissions)
    plugins.activate(manifest.id)
    assert plugins.run_command("test.hello") == "hello"
    assert plugins.contributions("panels") == {"test.panel": manifest.id}
    plugins.deactivate(manifest.id)
    assert plugins.contributions("panels") == {}
    plugins.activate(manifest.id)
    assert plugins.dispose(manifest.id) == []


def test_activation_failure_rolls_back_all_contributions():
    _workspace, plugins = runtime()
    manifest = PluginManifest(
        id="test.failure",
        version="1.0.0",
        name="Failure",
        type=PluginType.COMMAND,
        contributes=PluginContributions(commands=("test.transient",)),
        permissions=("command.register",),
    )

    def fail(context):
        context.register_command("test.transient", lambda: None)
        raise RuntimeError("boom")

    plugins.install(Plugin(manifest, fail), grants=manifest.permissions)
    with pytest.raises(RuntimeError, match="boom"):
        plugins.activate(manifest.id)
    assert plugins.state(manifest.id) == "installed"
    assert plugins.contributions("commands") == {}


def test_core_modules_do_not_import_concrete_host_or_editor():
    root = Path(__file__).resolve().parents[1] / "weavien" / "core"
    imported = set()
    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
    assert not any(name == "webview" or name.startswith(("pywebview", "codemirror")) for name in imported)
