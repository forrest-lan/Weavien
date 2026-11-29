"""Validate the complete, privacy-safe Windows onedir release contract."""
import json
from pathlib import Path
import sys

try:
    from tools.llama_runtime_manifest import validate_runtime_manifest
except ModuleNotFoundError:
    from llama_runtime_manifest import validate_runtime_manifest


SOURCE_ROOT = Path(__file__).resolve().parents[1]

ROOT_FILES = (
    "Weavien.exe",
    "README.md",
    "README.zh-CN.md",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
)

# Paths are relative to sys._MEIPASS at runtime. PyInstaller 6 onedir builds
# place that tree below ``_internal``; the fallback keeps the verifier useful
# for an older flat COLLECT without changing the runtime contract.
STATIC_RESOURCE_FILES = (
    "index.html",
    "template-editor.html",
    "favicon.ico",
    "assets/brand/weavien-app.ico",
    "assets/brand/weavien-mark.svg",
    "assets/brand/weavien-mark.png",
    "docs/MARKDOWN_USER_GUIDE.md",
    "docs/AI_PROMPT_GUIDE.md",
    "config/ai.example.json",
    "weavien/product_plugins/official_resources/layout.json",
    "weavien/product_plugins/official_resources/official_standard.docx",
)

RESOURCE_TREES = ("js", "css", "public", "templates")
DAILY_RECORDS = Path("templates/daily/records")


def source_resource_files(source_root: Path = SOURCE_ROOT) -> tuple[str, ...]:
    """Return the complete PyInstaller data-file contract, not a sample."""
    files = set(STATIC_RESOURCE_FILES)
    for tree in RESOURCE_TREES:
        base = source_root / tree
        if not base.is_dir():
            raise RuntimeError(f"declared resource tree missing from source: {tree}")
        for path in base.rglob("*"):
            relative = path.relative_to(source_root)
            if path.is_file() and not path.is_symlink() and not relative.is_relative_to(DAILY_RECORDS):
                files.add(relative.as_posix())
    for relative in files:
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise RuntimeError(f"unsafe runtime resource path: {relative}")
    return tuple(sorted(files))


RESOURCE_FILES = source_resource_files()

# Phase 1 intentionally ships no llama-server.  A future phase must populate
# this exact manifest before the verifier will permit that runtime into a bundle.
LLAMA_SERVER_RUNTIME_FILES: tuple[str, ...] = ()

PRIVATE_FILES = (
    "settings.json",
    "workspace.json",
    "workspace-recovery.json",
    "plugin-settings.json",
    "ai_templates.json",
    ".env",
)

PRIVATE_DIRECTORIES = ("logs", "cache", "knowledge", "models", ".pytest_cache", "__pycache__")


def resource_root(root: Path) -> Path:
    internal = root / "_internal"
    return internal if internal.is_dir() else root


def _missing_or_empty(path: Path) -> bool:
    try:
        return not path.is_file() or path.stat().st_size == 0
    except OSError:
        return True


def verify(root: Path) -> list[str]:
    root = Path(root).resolve()
    errors = []
    resources = resource_root(root)
    for relative in ROOT_FILES:
        if _missing_or_empty(root / relative):
            errors.append(f"required bundle file missing or empty: {relative}")
    for relative in RESOURCE_FILES:
        if _missing_or_empty(resources / relative):
            errors.append(f"required runtime resource missing or empty: {relative}")

    source_files = set(RESOURCE_FILES)
    for tree in RESOURCE_TREES:
        bundled = resources / tree
        if not bundled.is_dir():
            errors.append(f"required runtime resource directory missing: {tree}")
            continue
        for path in bundled.rglob("*"):
            if path.is_file() and path.relative_to(resources).as_posix() not in source_files:
                # Extra legal assets are allowed: the source manifest is a
                # completeness floor, not a destructive allow-list.
                continue

    if not (resources / "llama_cpp").is_dir():
        errors.append("llama_cpp package directory missing from the bundle")
    # llama-cpp-python's package includes platform-native DLLs; they must be
    # present in the _internal tree for a portable Windows build.
    dlls = [p for p in resources.rglob("*.dll")
            if p.name.lower().startswith(("llama", "libllama", "ggml", "libggml"))]
    if not dlls:
        errors.append("llama.cpp / ggml native DLLs missing from bundle")

    # collect_all('markitdown') deliberately materializes this package because
    # its DOCX/PDF converters are imported dynamically.
    if not (resources / "markitdown").is_dir():
        errors.append("markitdown converters missing from the bundle")

    for base in {root, resources}:
        if (base / DAILY_RECORDS).exists():
            errors.append(f"daily records must not be bundled: {(base / DAILY_RECORDS).relative_to(root)}")
        for name in PRIVATE_FILES:
            if (base / name).exists():
                errors.append(f"private user data must not be bundled: {(base / name).relative_to(root)}")
        for private_ai in ("ai.json", "ai_templates.json"):
            if (base / "config" / private_ai).exists():
                errors.append(f"private AI config must not be bundled: {(base / 'config' / private_ai).relative_to(root)}")
        for directory in PRIVATE_DIRECTORIES:
            if (base / directory).exists():
                errors.append(f"user data directory must not be bundled: {(base / directory).relative_to(root)}")

    for path in root.rglob("*"):
        if path.is_symlink():
            errors.append(f"symbolic link must not be bundled: {path.relative_to(root)}")
        elif path.is_file() and path.suffix.lower() == ".gguf":
            errors.append(f"local GGUF model must not be bundled: {path.relative_to(root)}")

    bundled_servers = [p for p in root.rglob("llama-server*.exe") if p.is_file()]
    runtime_manifest = resources / "runtime" / "llama-server-runtime.json"
    if bundled_servers or runtime_manifest.exists() or (resources / "runtime").exists():
        if bundled_servers and not runtime_manifest.is_file():
            errors.append("llama-server runtime is present without a declared file manifest")
        for server in bundled_servers:
            if server.parent != resources / "runtime":
                errors.append(f"llama-server executable outside declared runtime directory: {server.relative_to(root)}")
        errors.extend(validate_runtime_manifest(resources))
        if not bundled_servers:
            errors.append("llama-server manifest exists but no server executable is bundled")

    example = resources / "config" / "ai.example.json"
    if example.is_file():
        try:
            config = json.loads(example.read_text(encoding="utf-8"))
            if not isinstance(config, dict) or str(config.get("model_path") or "").strip():
                errors.append("config/ai.example.json must have an empty model_path")
            if isinstance(config, dict) and any(
                ("key" in key.lower() or "token" in key.lower())
                and not (key == "max_tokens" and type(value) is int)
                for key, value in config.items()
            ):
                errors.append("config/ai.example.json must not contain secret-bearing keys")
        except (OSError, UnicodeError, json.JSONDecodeError):
            errors.append("config/ai.example.json is not valid UTF-8 JSON")
    return errors


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("dist/Weavien")
    problems = verify(folder)
    for problem in problems:
        print("[Weavien] ERROR:", problem)
    if problems:
        sys.exit(1)
    print("[Weavien] Windows bundle resource, privacy and AI checks passed.")
    print("[Weavien] A clean-machine GGUF load test is still required before public distribution.")
