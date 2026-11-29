"""Stable identity and local metadata for a Weavien Workspace.

The configuration lives inside the workspace so it follows a folder rename or
move. It stores metadata only; document contents remain ordinary files.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

CONFIG_RELATIVE_PATH = Path(".weavien") / "workspace.json"
SCHEMA_VERSION = 1


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class WorkspaceIdentity:
    """Read/create workspace identity without changing user document files."""

    def __init__(self) -> None:
        self._lock = RLock()

    @staticmethod
    def config_path(directory: str | Path) -> Path:
        return Path(directory).expanduser().resolve() / CONFIG_RELATIVE_PATH

    def ensure(self, directory: str | Path, *, name: str | None = None) -> dict[str, Any]:
        root = Path(directory).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("workspace_directory_required")
        config = self.config_path(root)
        with self._lock:
            current: dict[str, Any] = {}
            if config.is_file():
                try:
                    loaded = json.loads(config.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        current = loaded
                except (OSError, json.JSONDecodeError):
                    # Preserve a corrupt file for inspection; never overwrite it.
                    raise ValueError("workspace_config_invalid") from None
            if current:
                workspace_id = str(current.get("workspace_id") or "").strip()
                if not workspace_id:
                    raise ValueError("workspace_config_missing_id")
                current.setdefault("schema_version", SCHEMA_VERSION)
                current.setdefault("name", name or root.name)
                current.setdefault("created_at", _utc_now())
                current["last_opened"] = _utc_now()
                current.setdefault("knowledge_policy", {
                    "include_as_source": True,
                    "include_patterns": ["**/*.md", "**/*.markdown", "**/*.txt"],
                    "exclude_patterns": [".weavien/**", ".git/**", ".venv/**", "venv/**", "node_modules/**"],
                })
            else:
                current = {
                    "schema_version": SCHEMA_VERSION,
                    "workspace_id": str(uuid.uuid4()),
                    "name": name or root.name,
                    "created_at": _utc_now(),
                    "last_opened": _utc_now(),
                    "knowledge_policy": {
                        "include_as_source": True,
                        "include_patterns": ["**/*.md", "**/*.markdown", "**/*.txt"],
                        "exclude_patterns": [".weavien/**", ".git/**", ".venv/**", "venv/**", "node_modules/**"],
                    },
                    "extensions": {},
                }
            config.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(current, ensure_ascii=False, indent=2) + "\n"
            temp = config.with_suffix(".json.tmp")
            temp.write_text(payload, encoding="utf-8")
            os.replace(temp, config)
            return {
                "workspace_id": current["workspace_id"],
                "name": current["name"],
                "config_path": str(config),
                "schema_version": current["schema_version"],
                "knowledge_policy": current["knowledge_policy"],
            }

    def read(self, directory: str | Path) -> dict[str, Any] | None:
        config = self.config_path(directory)
        if not config.is_file():
            return None
        try:
            value = json.loads(config.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise ValueError("workspace_config_invalid") from None
        if not isinstance(value, dict) or not str(value.get("workspace_id") or "").strip():
            raise ValueError("workspace_config_invalid")
        return value
