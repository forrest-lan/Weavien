"""Create a flat source ZIP, excluding private data by path and directory name.

Run from any directory: python tools/package_source_release.py OUTPUT.zip
"""
from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

ROOT_EXCLUDES = {
    'knowledge', 'build', 'dist', 'release', '.git', '.venv', '.venv-build', 'venv',
    # Development-only working directories created by this upgrade session.
    '_baseline', '_tools', '_tmp_runs', '.deps', '_tmp_pipdir', 'ofes',
    '.dsh', '.weavien', 'pytest-tmp',
}
ANY_EXCLUDES = {'.weavien', 'node_modules', '__pycache__', '.pytest_cache', '.idea', '.vscode',
                '.mypy_cache', '.ruff_cache'}
PRIVATE_ROOT_FILES = {
    'settings.json', 'workspace.json', 'workspace-recovery.json',
    'plugin-settings.json', 'ai_templates.json', '.env',
}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo', '.gguf', '.log', '.db', '.zip', '.sha256', '.tmp', '.p1-snapshot'}
# Runtime-critical source modules are explicit so a successful package cannot
# repeat the P1 delivery defect by silently omitting services/knowledge.
REQUIRED = (
    'app.py', 'services/knowledge/__init__.py',
    'services/knowledge/local_knowledge.py', 'services/knowledge/rag_service.py',
    'services/knowledge/retrieval_quality.py', 'services/knowledge/source_registry.py',
    'runtime/note_space.py', 'weavien/product_plugins/rag_knowledge.py',
    'weavien/ofes/knowledge_unit.py', 'tools/run_knowledge_unit.py',
    'tools/verify_knowledge_unit_standalone.py', 'config/ai.example.json', 'index.html',
)


def _excluded(rel: Path, path: Path, output: Path) -> bool:
    parts = rel.parts
    if not parts:
        return True
    if parts[0] in ROOT_EXCLUDES or parts[0].startswith('_tmp'):
        return True
    if ANY_EXCLUDES.intersection(parts):
        return True
    if path.resolve() == output or path.is_symlink():
        return True
    name = rel.name
    if len(parts) == 1 and (name in PRIVATE_ROOT_FILES or name.startswith('.env.')):
        return True
    if rel.as_posix() in {'config/ai.json', 'config/ai_templates.json'}:
        return True
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    if '.sqlite3' in name or name.endswith('-wal') or name.endswith('-shm'):
        return True
    return False


def _walk(root: Path, output: Path):
    """Walk without descending into excluded directories (safe for odd ACLs)."""
    for directory, dirnames, filenames in os.walk(root):
        base = Path(directory)
        kept = []
        for name in sorted(dirnames):
            rel = (base / name).relative_to(root)
            if _excluded(rel, base / name, output):
                continue
            kept.append(name)
        dirnames[:] = kept
        for name in sorted(filenames):
            path = base / name
            rel = path.relative_to(root)
            if _excluded(rel, path, output):
                continue
            yield path, rel


def package_source(root: Path, output: Path) -> Path:
    root = root.resolve()
    output = output.resolve()
    files = sorted(_walk(root, output), key=lambda item: item[1].as_posix())
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path, rel in files:
            archive.write(path, rel.as_posix())
    with zipfile.ZipFile(output) as archive:
        if archive.testzip():
            raise RuntimeError('Source ZIP integrity check failed')
        names = set(archive.namelist())
        for required in REQUIRED:
            if required not in names:
                raise RuntimeError(f'Required source resource missing: {required}')
        for path, rel in files:
            if rel.suffix == '.py' and rel.as_posix() not in names:
                raise RuntimeError(f'Source module missing: {rel}')
        for name in names:
            lowered = name.lower()
            parts = Path(name).parts
            if ('.weavien' in parts or 'node_modules/' in lowered or '__pycache__/' in lowered
                    or lowered.endswith(('.sqlite3', '.gguf', '.log', '.pyc', '.p1-snapshot'))
                    or lowered.startswith(('knowledge/', 'pytest-tmp/', 'settings.json',
                                           'workspace-recovery.json', 'config/ai.json'))):
                raise RuntimeError(f'Private or generated artifact leaked into ZIP: {name}')
    return output


if __name__ == '__main__':
    print(package_source(Path(__file__).resolve().parents[1], Path(sys.argv[1])))
