"""Persistent registry for explicitly authorized Knowledge Base sources."""
from __future__ import annotations

import json
import os
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class KnowledgeSourceRegistry:
    """Metadata registry only; source files and the RAG index remain elsewhere."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "sources": {}}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise ValueError("knowledge_source_registry_invalid") from None
        if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
            raise ValueError("knowledge_source_registry_invalid")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, self.path)

    def list_sources(self) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            sources = sorted(data["sources"].values(), key=lambda x: (x.get("source_type", ""), x.get("name", "").casefold()))
            return {"ok": True, "sources": sources, "count": len(sources)}

    def register_workspace(self, workspace: dict[str, Any], directory: str | Path) -> dict[str, Any]:
        root = Path(directory).expanduser().resolve(strict=True)
        workspace_id = str(workspace.get("workspace_id") or "").strip()
        if not workspace_id:
            raise ValueError("workspace_id_required")
        source_id = "workspace:" + workspace_id
        with self._lock:
            data = self._read()
            previous = data["sources"].get(source_id, {})
            for existing in data["sources"].values():
                if existing.get("source_type") == "workspace":
                    existing["active"] = False
            item = {
                **previous,
                "source_id": source_id,
                "source_type": "workspace",
                "workspace_id": workspace_id,
                "name": str(workspace.get("name") or root.name),
                "source_uri": str(root),
                "enabled": bool(workspace.get("knowledge_policy", {}).get("include_as_source", True)),
                "active": True,
                "index_status": previous.get("index_status", "pending"),
                "created_at": previous.get("created_at", _now()),
                "updated_at": _now(),
                "last_indexed": previous.get("last_indexed"),
            }
            data["sources"][source_id] = item
            self._write(data)
            return dict(item)

    def _register_external(self, path: str | Path, *, folder: bool, name: str | None = None) -> dict[str, Any]:
        target = Path(path).expanduser().resolve(strict=True)
        if folder and not target.is_dir():
            raise ValueError("knowledge_source_folder_required")
        if not folder and not target.is_file():
            raise ValueError("knowledge_source_file_required")
        source_type = "external_folder" if folder else "external_file"
        digest = hashlib.sha256(str(target).casefold().encode("utf-8")).hexdigest()[:24]
        source_id = f"{source_type.replace('_', '-')}:{digest}"
        now = _now()
        with self._lock:
            data = self._read()
            previous = data["sources"].get(source_id, {})
            item = {
                **previous,
                "source_id": source_id,
                "source_type": source_type,
                "workspace_id": None,
                "name": name or target.name,
                "source_uri": str(target),
                "enabled": True,
                "active": True,
                "index_status": "ready" if folder is False else previous.get("index_status", "pending"),
                "created_at": previous.get("created_at", now),
                "updated_at": now,
                "last_indexed": now if folder is False else previous.get("last_indexed"),
            }
            data["sources"][source_id] = item
            self._write(data)
            return dict(item)

    def register_external_folder(self, directory: str | Path, *, name: str | None = None) -> dict[str, Any]:
        return self._register_external(directory, folder=True, name=name)

    def register_external_file(self, file_path: str | Path, *, name: str | None = None) -> dict[str, Any]:
        return self._register_external(file_path, folder=False, name=name)

    def update_status(self, source_id: str, status: str, *, last_indexed: str | None = None) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            item = data["sources"].get(str(source_id))
            if item is None:
                return {"ok": False, "error": "source_not_found"}
            item["index_status"] = str(status)
            item["updated_at"] = _now()
            if last_indexed:
                item["last_indexed"] = last_indexed
            self._write(data)
            return {"ok": True, "source": dict(item)}

    def remove(self, source_id: str) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            item = data["sources"].get(str(source_id))
            if item is None:
                return {"ok": False, "error": "source_not_found"}
            if item.get("source_type") == "workspace":
                return {"ok": False, "error": "workspace_source_cannot_be_removed"}
            del data["sources"][str(source_id)]
            self._write(data)
            return {"ok": True, "source": dict(item), "files_deleted": False}
