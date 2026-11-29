from __future__ import annotations

import pytest

from weavien.core import ContentRegistry, InteractionService, PresentationService, StaticBehaviorProvider
from weavien.core.format_router import FormatParserRouter
from weavien.core.kernel import WeavienKernel
from weavien.core.workspace import DocumentWorkspace
from weavien.extensions.markdown import build_markdown_plugin
from weavien.extensions.org import build_org_plugin
from weavien.interfaces import DocumentProtocolAPI


def composition(text: str, path: str):
    workspace = DocumentWorkspace(text, path=path)
    registry = ContentRegistry()
    kernel = WeavienKernel(workspace, content_registry=registry)
    markdown = build_markdown_plugin()
    org = build_org_plugin()
    kernel.plugins.install_many((markdown, org))
    kernel.plugins.activate(markdown.manifest.id)
    kernel.plugins.activate(org.manifest.id)
    router = FormatParserRouter(registry)
    api = DocumentProtocolAPI(
        workspace,
        PresentationService(router, registry.presentation),
        StaticBehaviorProvider(),
        InteractionService(router, registry.interaction),
        registry,
    )
    return workspace, kernel, registry, router, api


def test_markdown_commit_keeps_immediate_presentation_and_interaction():
    workspace, _kernel, _registry, _router, api = composition("# Old", "notes.md")
    before = api.presentation_get(0, "main")["presentation"]
    assert before["items"][0]["renderer"] == "heading"

    ack = api.document_commit({
        "documentId": "main",
        "baseRevision": 0,
        "mutations": [{"op": "replace", "range": {"from": 0, "to": 5}, "text": "# 新🚀"}],
        "origin": "test",
    })
    assert ack["ok"] and ack["ack"]["revision"] == 1
    after = api.presentation_get(1, "main")["presentation"]
    heading = after["items"][0]
    assert heading["renderer"] == "heading"
    assert heading["source"] == {"from": 0, "to": 5}  # UTF-16 transport units
    assert heading["data"]["markerRange"] == {"from": 0, "to": 1}
    assert heading["data"]["contentRange"] == {"from": 2, "to": 5}

    task = api.document_open_text("- [ ] 中文🚀", "tasks.md")
    view = api.presentation_get(task["snapshot"]["revision"], "main")["presentation"]
    checkbox = next(item for item in view["items"] if item["renderer"] == "task-checkbox")
    resolution = api.interaction_resolve({
        "documentId": "main",
        "revision": task["snapshot"]["revision"],
        "type": "task.toggle",
        "itemId": checkbox["id"],
        "data": {},
    })
    assert resolution["ok"]
    assert resolution["resolution"]["mutations"][0]["text"] == "[x]"
    assert workspace.snapshot("main").text == "- [ ] 中文🚀"


def test_org_heading_uses_generic_presentation_and_utf16_ranges():
    _workspace, _kernel, _registry, _router, api = composition("😀\n* 标题🚀", "notes.org")
    result = api.presentation_get(0, "main")["presentation"]
    assert (result["documentId"], result["revision"]) == ("main", 0)
    heading = next(item for item in result["items"] if item["renderer"] == "heading")
    assert heading["data"] == {
        "type": "heading",
        "level": 1,
        "text": "标题🚀",
        "markerRange": {"from": 3, "to": 4},
        "contentRange": {"from": 5, "to": 9},
        "titleRange": {"from": 5, "to": 9},
    }
    assert heading["source"] == {"from": 3, "to": 9}


def test_org_todo_done_presentation_keeps_status_outside_hidden_prefix():
    _workspace, _kernel, _registry, _router, api = composition(
        "* TODO 中文🚀\n** DONE Complete", "status.org"
    )
    items = api.presentation_get(0, "main")["presentation"]["items"]
    todo, done = (item["data"] for item in items if item["renderer"] == "heading")
    assert todo["markerRange"] == {"from": 0, "to": 1}
    assert todo["contentRange"] == {"from": 2, "to": 11}
    assert todo["todoRange"] == {"from": 2, "to": 6}
    assert todo["titleRange"] == {"from": 7, "to": 11}
    assert (todo["todo"], todo["text"]) == ("TODO", "中文🚀")
    assert done["level"] == 2
    assert (done["todo"], done["text"]) == ("DONE", "Complete")


def test_org_commit_updates_revision_and_heading_presentation():
    _workspace, _kernel, _registry, _router, api = composition("* Heading", "edit.org")
    ack = api.document_commit({
        "documentId": "main",
        "baseRevision": 0,
        "mutations": [{"op": "replace", "range": {"from": 2, "to": 9}, "text": "Updated"}],
        "origin": "test",
    })
    assert ack["ok"] and ack["ack"]["revision"] == 1
    assert api.presentation_get(0, "main") == {
        "ok": False,
        "error": "revision_mismatch",
        "revision": 1,
    }
    heading = api.presentation_get(1, "main")["presentation"]["items"][0]
    assert heading["data"]["text"] == "Updated"
    assert heading["data"]["contentRange"] == {"from": 2, "to": 9}


def test_multitab_routing_uses_each_documents_path_metadata_and_revision():
    workspace, _kernel, _registry, _router, api = composition("# Markdown", "one.md")
    org = api.document_open_new("* Org", "two.org")["snapshot"]
    md = workspace.snapshot("main")
    workspace.update_metadata(org["documentId"], {"format": "org"}, expected_revision=org["revision"])

    api.document_activate("main")
    org_view = api.presentation_get(org["revision"], org["documentId"])
    md_view = api.presentation_get(md.revision, md.document_id)
    assert org_view["presentation"]["items"][0]["data"]["text"] == "Org"
    assert md_view["presentation"]["items"][0]["renderer"] == "heading"
    assert workspace.active_document_id == "main"
    assert workspace.snapshot(org["documentId"]).path == "two.org"
    assert workspace.snapshot(org["documentId"]).metadata["format"] == "org"


def test_format_plugins_unregister_and_recover_without_lifecycle_changes():
    _workspace, kernel, registry, router, _api = composition("* Heading", "notes.org")
    assert registry.format_ids() == ("markdown", "org")
    kernel.plugins.deactivate("weavien.org")
    with pytest.raises(LookupError, match="org"):
        router.parse(_workspace.snapshot("main"))
    assert registry.format_ids() == ("markdown",)
    kernel.plugins.activate("weavien.org")
    assert router.parse(_workspace.snapshot("main")).nodes[0].attrs["text"] == "Heading"
