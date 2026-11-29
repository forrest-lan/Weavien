"""Read-only note-space discovery for the RAG index."""
from __future__ import annotations

from pathlib import Path
import fnmatch


def _matches_pattern(relative: str, pattern: str) -> bool:
    """Match Workspace globs, including root files for a leading ``**/``."""
    return (fnmatch.fnmatch(relative, pattern) or Path(relative).match(pattern)
            or (pattern.startswith("**/") and fnmatch.fnmatch(relative, pattern[3:])))


class NoteSpaceProvider:
    """Expose the explicitly configured workspace folder, never the app root."""

    def __init__(self, host, *, directory: str | Path | None = None):
        self.host = host
        self._directory = None if directory is None else Path(directory).expanduser().resolve()

    def configured_directory(self) -> str | None:
        # A selected Workspace has priority. Never fall back to the
        # application root for Agent file access.
        if self._directory is not None:
            return str(self._directory) if self._directory.is_dir() else None
        value = str(self.host.settings.get("files.workspaceDirectory") or "").strip()
        if not value:
            value = str(self.host.settings.get("files.currentDirectory") or "").strip()
        if not value:
            return None
        try:
            path = Path(value).expanduser().resolve()
        except (OSError, ValueError):
            return None
        return str(path) if path.is_dir() else None

    def workspace_metadata(self) -> dict | None:
        directory = self.configured_directory()
        if not directory:
            return None
        try:
            return self.host.workspace_identity.ensure(directory)
        except (AttributeError, OSError, ValueError):
            return None

    def list_files(self, *, limit: int = 5000) -> list[dict]:
        root = self.configured_directory()
        if not root:
            return []
        files = []
        allowed = {".md", ".markdown", ".txt"}
        root_path = Path(root)
        policy = {}
        try:
            policy = self.workspace_metadata().get("knowledge_policy", {}) if self.workspace_metadata() else {}
        except (OSError, ValueError, AttributeError):
            policy = {}
        if policy.get("include_as_source", True) is False:
            return []
        includes = policy.get("include_patterns") or ["**/*.md", "**/*.markdown", "**/*.txt"]
        excludes = policy.get("exclude_patterns") or []
        for path in sorted(root_path.rglob("*")):
            try:
                if not path.is_file() or path.suffix.lower() not in allowed:
                    continue
                relative = path.relative_to(root_path).as_posix()
                if includes and not any(_matches_pattern(relative, pattern) for pattern in includes):
                    continue
                if any(_matches_pattern(relative, pattern) for pattern in excludes):
                    continue
                stat = path.stat()
                files.append({"path": str(path), "title": path.stem, "mtime_ns": stat.st_mtime_ns})
                if len(files) >= max(1, int(limit)):
                    break
            except OSError:
                continue
        return files

    def resolve_note(self, path: str) -> Path:
        """Read-only note locator, constrained to the configured workspace.

        Do not trust a model-provided absolute path or a symlink escape.
        """
        root_value = self.configured_directory()
        if not root_value:
            raise PermissionError("note_workspace_not_configured")
        root = Path(root_value).resolve(strict=True)
        candidate = Path(str(path or ""))
        if not str(path or "").strip():
            raise ValueError("note_path_required")
        candidate = candidate if candidate.is_absolute() else root / candidate
        if candidate.is_symlink():
            raise PermissionError("note_symlink_not_allowed")
        candidate = candidate.resolve(strict=True)
        if root not in candidate.parents or candidate.suffix.lower() not in {".md", ".markdown", ".txt"}:
            raise PermissionError("note_outside_workspace")
        if not candidate.is_file() or candidate.stat().st_size > 512_000:
            raise ValueError("note_unavailable_or_too_large")
        return candidate

    def read_text(self, path: str) -> str:
        return self.resolve_note(path).read_text(encoding="utf-8-sig", errors="replace")

    def read_note(self, path: str, max_chars: int = 5000) -> dict:
        max_chars = max(100, min(int(max_chars), 5000))
        target = self.resolve_note(path)
        content = target.read_text(encoding="utf-8-sig", errors="replace")
        return {"ok": True, "path": str(target), "title": target.stem,
                "text": content[:max_chars], "truncated": len(content) > max_chars}

    def extract_tasks(self, path: str, limit: int = 50) -> dict:
        import re
        target = self.resolve_note(path)
        text = target.read_text(encoding="utf-8-sig", errors="replace")
        matches = []
        for lineno, line in enumerate(text.splitlines(), 1):
            matched = re.match(r"^\s*[-*+]\s+\[([ xX])\]\s+(.+)$", line)
            if matched:
                matches.append({"line": lineno, "done": matched.group(1).lower() == "x",
                                "text": matched.group(2)[:500]})
            if len(matches) >= max(1, min(int(limit), 50)):
                break
        return {"ok": True, "path": str(target), "tasks": matches}

