"""Narrow P3.2 bridge to the existing Weavien Markdown store and file service.

This is a test composition only. Persistence remains in Weavien's existing
FileSystemService, while revision/identity/commit authority remains in its
DocumentWorkspace and DocumentStore.
"""
from __future__ import annotations

import sys
from pathlib import Path

_LAB_ROOT = Path(__file__).resolve().parents[1]
_SOURCE_ROOT = _LAB_ROOT / "source"
if str(_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_SOURCE_ROOT))

from weavien.contracts import CommitRequest  # noqa: E402
from weavien.core.workspace import DocumentWorkspace  # noqa: E402
from weavien.interfaces.offset_space import convert_offsets  # noqa: E402
from runtime.files import FileSystemService  # noqa: E402


class P3_2DocumentService:
    """Test-sized orchestration over real Weavien workspace and file APIs."""

    def __init__(self, default_path: str | Path | None = None):
        self.default_path = Path(default_path or (_LAB_ROOT / "p3_2_fixtures" / "adapter.md")).resolve()
        self.workspace = DocumentWorkspace()
        self.files = FileSystemService()
        self.active_document_id = None

    def handle(self, message_type: str, payload: dict) -> dict:
        method = {
            "document.open": self.open_document,
            "document.snapshot": self.snapshot,
            "document.commit": self.commit,
            "document.save": self.save,
            "document.reload": self.reload,
        }.get(str(message_type))
        if method is None:
            return {"ok": False, "error": "unsupported_document_operation"}
        try:
            return method(payload or {})
        except Exception as error:
            return {"ok": False, "error": type(error).__name__, "message": str(error)[:240]}

    def open_document(self, payload: dict) -> dict:
        path = Path(payload.get("path") or self.default_path).resolve()
        result = self.files.open_markdown(str(path))
        if not result.get("ok") or result.get("cancelled"):
            return result
        snapshot, _reused = self.workspace.open_document(result["text"], path=result["path"])
        self.active_document_id = snapshot.document_id
        return {"ok": True, "snapshot": snapshot.to_dict()}

    def snapshot(self, payload: dict) -> dict:
        document_id = str(payload.get("documentId") or self.active_document_id or "")
        if not document_id:
            return {"ok": False, "error": "document_not_open"}
        return {"ok": True, "snapshot": self.workspace.snapshot(document_id).to_dict()}

    def commit(self, payload: dict) -> dict:
        document_id = str(payload.get("documentId") or self.active_document_id or "")
        if not document_id:
            return {"ok": False, "error": "document_not_open"}
        base = self.workspace.snapshot(document_id)
        # The browser/editor protocol uses UTF-16 units; the existing Python
        # DocumentStore uses code points. Reuse Weavien's conversion boundary.
        converted = convert_offsets(dict(payload), base.text, direction="in")
        request = CommitRequest.from_dict(converted)
        ack = self.workspace.commit(request)
        current = self.workspace.snapshot(document_id)
        ack_payload = ack.to_dict()
        if ack.ok:
            ack_payload = convert_offsets(ack_payload, base.text, direction="out")
        return {"ok": ack.ok, "ack": ack_payload, "snapshot": current.to_dict()}

    def save(self, payload: dict) -> dict:
        document_id = str(payload.get("documentId") or self.active_document_id or "")
        if not document_id:
            return {"ok": False, "error": "document_not_open"}
        snapshot = self.workspace.snapshot(document_id)
        target = str(payload.get("path") or snapshot.path or "").strip()
        if not target:
            return {"ok": False, "error": "save_path_required"}
        result = self.files.save_markdown(target, snapshot.text)
        if not result.get("ok") or result.get("cancelled"):
            return result
        saved = self.workspace.mark_saved(document_id, path=result["path"], saved_revision=snapshot.revision)
        return {"ok": True, "snapshot": saved.to_dict(), "path": result["path"]}

    def reload(self, payload: dict) -> dict:
        document_id = str(payload.get("documentId") or self.active_document_id or "")
        if not document_id:
            return {"ok": False, "error": "document_not_open"}
        snapshot = self.workspace.snapshot(document_id)
        path = str(payload.get("path") or snapshot.path or "")
        result = self.files.read_markdown_text(path)
        if not result.get("ok"):
            return result
        try:
            reloaded = self.workspace.reload_external(
                document_id, result["text"], path=result["path"], expected_revision=snapshot.revision
            )
        except ValueError as error:
            return {"ok": False, "error": "external_change_conflict", "message": str(error)}
        return {"ok": True, "snapshot": reloaded.to_dict()}
