"""Bounded, read-only local search. All offsets refer to LF text / JS UTF-16.

The bridge supplies an authorized workspace root; callers cannot supply paths.
Jobs own transient results only, never Source or editor state.
"""
from __future__ import annotations

import bisect
import logging
import os
import re
import threading
import uuid
from pathlib import Path


TEXT_SUFFIXES = frozenset(".md .markdown .txt .text .rst .csv .tsv .json .jsonl .yaml .yml .toml .ini .cfg .log .py .js .mjs .cjs .ts .tsx .jsx .html .htm .css .scss .xml .svg .sql .sh .ps1 .c .h .cpp .hpp .java .rs .go".split())
IGNORED = frozenset("node_modules vendor dist build target venv env __pycache__".split())
MAX_BYTES = 2 * 1024 * 1024
logger = logging.getLogger(__name__)


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def search_files(root: Path, query: str, cancel: threading.Event, *, limit=500):
    """Literal, case-insensitive, non-overlapping matches; skip links and caches."""
    query = query.replace("\r\n", "\n").replace("\r", "\n")
    if not query:
        raise ValueError("请输入搜索内容")
    root = root.resolve(strict=True)
    limit = max(1, min(500, int(limit)))
    count = 0
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    for directory, dirs, names in os.walk(root, followlinks=False):
        if cancel.is_set():
            return
        dirs[:] = [name for name in dirs if not name.startswith(".") and name.lower() not in IGNORED
                   and not (Path(directory) / name).is_symlink()
                   and not getattr(Path(directory) / name, "is_junction", lambda: False)()]
        for name in names:
            if cancel.is_set():
                return
            path = Path(directory) / name
            if name.startswith(".") or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.is_symlink() or not path.resolve().is_relative_to(root):
                    continue
                # Bounded read even if the file grows while searching.
                with path.open("rb") as stream:
                    raw = stream.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES or b"\x00" in raw:
                    continue
                text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
                if any(ord(ch) < 32 and ch not in "\n\t\f" for ch in text):
                    continue
            except (OSError, UnicodeError, ValueError):
                continue
            starts = [0] + [i + 1 for i, ch in enumerate(text) if ch == "\n"]
            position = 0
            while not cancel.is_set():
                match = pattern.search(text, position)
                if match is None:
                    break
                start, end = match.span()
                line_index = bisect.bisect_right(starts, start) - 1
                line_start = starts[line_index]
                yield {"path": str(path.resolve()), "relativePath": path.relative_to(root).as_posix(),
                       "line": line_index + 1, "column": utf16_length(text[line_start:start]) + 1,
                       "match": match.group(), "snippet": text[max(line_start, start - 60):min(len(text), end + 100)].replace("\n", " ↵ ")}
                count += 1
                if count >= limit:
                    return
                position = end


class FolderSearchService:
    """One worker at a time. Poll snapshots are bounded; cancellation is cooperative."""

    def __init__(self):
        self._lock = threading.Lock()
        self._job = None

    def start(self, root: Path, query: str, limit=500):
        query = str(query)
        if not query or len(query) > 10000:
            return {"ok": False, "error": "搜索内容须为 1–10000 个字符"}
        with self._lock:
            if self._job and not self._job["done"]:
                return {"ok": False, "error": "请先取消并等待上一次搜索结束"}
            job = {"id": uuid.uuid4().hex, "cancel": threading.Event(), "results": [],
                   "done": False, "error": None, "limit": max(1, min(500, int(limit))), "directory": str(root)}
            self._job = job

        def run():
            try:
                for result in search_files(root, query, job["cancel"], limit=job["limit"]):
                    with self._lock:
                        job["results"].append(result)
            except Exception as exc:
                logger.exception("Folder search failed")
                with self._lock:
                    job["error"] = "无法读取搜索目录，请检查目录是否存在及访问权限" if isinstance(exc, OSError) else "搜索失败，请重试"
            finally:
                with self._lock:
                    job["done"] = True

        threading.Thread(target=run, daemon=True, name="folder-search").start()
        return {"ok": True, "id": job["id"], "directory": str(root)}

    def poll(self, job_id):
        with self._lock:
            job = self._job
            if not job or job["id"] != job_id:
                return {"ok": False, "error": "搜索已失效"}
            return {"ok": True, "id": job_id, "results": list(job["results"]), "done": job["done"],
                    "cancelled": job["cancel"].is_set(), "limited": len(job["results"]) >= job["limit"], "error": job["error"]}

    def cancel(self, job_id):
        with self._lock:
            if self._job and self._job["id"] == job_id:
                self._job["cancel"].set()
        return {"ok": True}
