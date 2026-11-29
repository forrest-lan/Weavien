"""Validate an explicitly pinned, redistributable llama-server runtime.

No downloads, auto-discovery or inferred hashes are permitted here.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

MANIFEST_NAME = "llama-server-runtime.json"
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def validate_runtime_manifest(resources: Path, *, manifest_relative: str = "runtime/llama-server-runtime.json") -> list[str]:
    resources = Path(resources)
    errors: list[str] = []
    manifest = resources / manifest_relative
    if not manifest.is_file() or manifest.is_symlink():
        return [f"llama-server runtime manifest missing or unsafe: {manifest_relative}"]
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ["llama-server runtime manifest is not valid UTF-8 JSON"]
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        return ["llama-server runtime manifest schema_version must be 1"]
    for field in ("runtime_version", "source_url", "license", "architecture"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append(f"llama-server runtime manifest missing {field}")
    if data.get("architecture") != "windows-x64":
        errors.append("llama-server runtime architecture must be windows-x64")
    files = data.get("files")
    if not isinstance(files, list) or not files:
        return errors + ["llama-server runtime manifest files must be a nonempty list"]
    declared: set[str] = set()
    executable_count = 0
    for entry in files:
        if not isinstance(entry, dict):
            errors.append("invalid llama-server runtime file entry")
            continue
        rel, digest = entry.get("path"), entry.get("sha256")
        if not isinstance(rel, str) or not rel or "\\" in rel:
            errors.append("invalid llama-server runtime relative path")
            continue
        pure = PurePosixPath(rel)
        if pure.is_absolute() or ".." in pure.parts or len(pure.parts) < 2 or pure.parts[0] != "runtime":
            errors.append(f"unsafe llama-server runtime path: {rel}")
            continue
        if rel in declared:
            errors.append(f"duplicate llama-server runtime path: {rel}")
            continue
        declared.add(rel)
        if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
            errors.append(f"invalid llama-server runtime SHA-256: {rel}")
            continue
        target = resources.joinpath(*pure.parts)
        if target.is_symlink() or not target.is_file():
            errors.append(f"llama-server runtime file missing or unsafe: {rel}")
            continue
        if target.stat().st_size == 0:
            errors.append(f"llama-server runtime file empty: {rel}")
            continue
        h = hashlib.sha256()
        with target.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != digest.lower():
            errors.append(f"llama-server runtime SHA-256 mismatch: {rel}")
        if pure.name.lower() == "llama-server.exe":
            executable_count += 1
    if executable_count != 1:
        errors.append("llama-server runtime must declare exactly one llama-server.exe")
    runtime_root = resources / "runtime"
    if runtime_root.is_dir():
        for file in runtime_root.rglob("*"):
            if file.is_symlink():
                errors.append(f"llama-server runtime symlink forbidden: {file.relative_to(resources)}")
            elif file.is_file() and file != manifest and file.relative_to(resources).as_posix() not in declared:
                errors.append(f"undeclared llama-server runtime file: {file.relative_to(resources)}")
    return errors
