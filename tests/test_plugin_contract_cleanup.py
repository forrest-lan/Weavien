from __future__ import annotations

import pytest

from weavien.contracts import PluginCapability, PluginContributions, PluginManifest, PluginType
from weavien.core.format_router import FormatParserRouter
from weavien.core.kernel import WeavienKernel
from weavien.core.plugin_runtime import Plugin
from weavien.core.workspace import DocumentWorkspace
from weavien.extensions.base import NodePresentationPlugin
from weavien.extensions.markdown import build_markdown_plugin
from weavien.extensions.org import build_org_plugin
from weavien.product_plugins.builtins import build_workspace_status_plugin


class Parser:
    def __init__(self, name: str):
        self.name = name

    def parse(self, snapshot):
        return self.name, snapshot.revision


def test_legacy_structure_parser_compatibility_lifecycle_is_preserved():
    runtime = WeavienKernel(DocumentWorkspace("legacy")).plugins
    parser = Parser("legacy")
    plugin = Plugin(
        PluginManifest(
            id="test.legacy-structure",
            version="1.0",
            name="Legacy structure parser",
            type=PluginType.LANGUAGE,
            capabilities=(PluginCapability.STRUCTURE,),
        ),
        lambda _context: None,
        structure_parser=parser,
    )

    runtime.install(plugin)
    runtime.activate(plugin.manifest.id)
    assert runtime.content.require_structure_parser() is parser
    assert runtime.content.format_ids() == ()

    runtime.deactivate(plugin.manifest.id)
    with pytest.raises(RuntimeError, match="no structure parser"):
        runtime.content.require_structure_parser()

    runtime.activate(plugin.manifest.id)
    assert runtime.content.require_structure_parser() is parser


def test_markdown_content_contributions_detach_and_restore_together():
    runtime = WeavienKernel(DocumentWorkspace("# Heading", path="note.md")).plugins
    markdown = build_markdown_plugin()
    runtime.install(markdown)
    runtime.activate(markdown.manifest.id)

    assert runtime.content.format_ids() == ("markdown",)
    assert "heading" in runtime.content.presentation.node_types()
    assert set(runtime.content.interaction.intent_types()) == {
        "task.toggle", "table.apply", "mindmap.apply",
    }

    runtime.deactivate(markdown.manifest.id)
    assert runtime.content.format_ids() == ()
    assert runtime.content.presentation.node_types() == ()
    assert runtime.content.interaction.intent_types() == ()

    runtime.activate(markdown.manifest.id)
    assert runtime.content.format_ids() == ("markdown",)
    assert "heading" in runtime.content.presentation.node_types()
    assert "task.toggle" in runtime.content.interaction.intent_types()


def test_format_plugins_and_real_feature_plugin_share_one_runtime():
    workspace = DocumentWorkspace("# Heading", path="note.md")
    runtime = WeavienKernel(workspace).plugins
    markdown = build_markdown_plugin()
    org = build_org_plugin()
    feature = build_workspace_status_plugin()
    runtime.install_many((markdown, org, (feature, feature.manifest.permissions)))

    for plugin in (markdown, org, feature):
        runtime.activate(plugin.manifest.id)

    router = FormatParserRouter(runtime.content)
    assert router.parse(workspace.snapshot("main")).revision == 0
    assert runtime.run_command("workspace.status", "main")["characters"] == len("# Heading")

    runtime.deactivate(org.manifest.id)
    assert runtime.state(feature.manifest.id) == "running"
    assert runtime.run_command("workspace.status", "main")["revision"] == 0
    assert runtime.content.format_ids() == ("markdown",)


def test_activation_failure_rolls_back_content_and_feature_contributions():
    runtime = WeavienKernel(DocumentWorkspace("text")).plugins
    manifest = PluginManifest(
        id="test.mixed-failure",
        version="1.0",
        name="Mixed failure",
        type=PluginType.LANGUAGE,
        capabilities=(PluginCapability.STRUCTURE, PluginCapability.PRESENTATION),
        contributes=PluginContributions(commands=("test.transient",)),
        permissions=("command.register",),
    )

    def fail(context):
        context.register_command("test.transient", lambda: None)
        raise RuntimeError("boom")

    plugin = Plugin(
        manifest,
        fail,
        format_parsers=(("broken", Parser("broken")),),
        presentation_plugins=(NodePresentationPlugin("broken", "broken"),),
    )
    runtime.install(plugin, grants=manifest.permissions)

    with pytest.raises(RuntimeError, match="boom"):
        runtime.activate(manifest.id)

    assert runtime.state(manifest.id) == "installed"
    assert runtime.content.format_ids() == ()
    assert runtime.content.presentation.node_types() == ()
    assert runtime.contributions("commands") == {}
