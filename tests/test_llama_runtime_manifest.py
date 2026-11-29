import hashlib
import json
from pathlib import Path

from tools.llama_runtime_manifest import validate_runtime_manifest


def fixture(tmp_path):
    runtime = tmp_path / 'runtime'
    runtime.mkdir()
    exe = runtime / 'llama-server.exe'
    dll = runtime / 'ggml.dll'
    exe.write_bytes(b'fixture executable')
    dll.write_bytes(b'fixture dll')
    files = [
        {'path': 'runtime/' + f.name, 'sha256': hashlib.sha256(f.read_bytes()).hexdigest()}
        for f in (exe, dll)
    ]
    manifest = runtime / 'llama-server-runtime.json'
    manifest.write_text(json.dumps({
        'schema_version': 1, 'runtime_version': 'fixture',
        'source_url': 'https://example.invalid/fixture', 'license': 'fixture',
        'architecture': 'windows-x64', 'files': files,
    }), encoding='utf-8')
    return manifest, exe, dll


def test_valid_manifest(tmp_path):
    fixture(tmp_path)
    assert validate_runtime_manifest(tmp_path) == []


def test_missing_manifest(tmp_path):
    assert any('missing' in e for e in validate_runtime_manifest(tmp_path))


def test_changed_dll_rejected(tmp_path):
    _, _, dll = fixture(tmp_path)
    dll.write_bytes(b'tampered')
    assert any('mismatch' in e for e in validate_runtime_manifest(tmp_path))


def test_undeclared_dll_rejected(tmp_path):
    fixture(tmp_path)
    (tmp_path / 'runtime' / 'extra.dll').write_bytes(b'extra')
    assert any('undeclared' in e for e in validate_runtime_manifest(tmp_path))


def test_missing_exe_rejected(tmp_path):
    _, exe, _ = fixture(tmp_path)
    exe.unlink()
    assert any('missing' in e for e in validate_runtime_manifest(tmp_path))


def test_unsafe_relative_path_rejected(tmp_path):
    manifest, _, _ = fixture(tmp_path)
    data = json.loads(manifest.read_text())
    data['files'][0]['path'] = 'runtime/../../evil.exe'
    manifest.write_text(json.dumps(data))
    assert any('unsafe' in e for e in validate_runtime_manifest(tmp_path))


def test_duplicate_entry_rejected(tmp_path):
    manifest, _, _ = fixture(tmp_path)
    data = json.loads(manifest.read_text())
    data['files'].append(data['files'][0])
    manifest.write_text(json.dumps(data))
    assert any('duplicate' in e for e in validate_runtime_manifest(tmp_path))
