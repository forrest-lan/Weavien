import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from package_windows_release import VERSION, package
from verify_windows_bundle import RESOURCE_FILES, RESOURCE_TREES, ROOT_FILES, verify


def complete_bundle(root: Path) -> Path:
    resources = root / "_internal"
    resources.mkdir(parents=True)
    for relative in ROOT_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"bundle")
    for relative in RESOURCE_FILES:
        path = resources / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if relative == "config/ai.example.json":
            path.write_text(json.dumps({"provider": "llama.cpp", "model_path": ""}), encoding="utf-8")
        else:
            path.write_bytes(b"resource")
    (resources / "llama_cpp").mkdir()
    (resources / "llama_cpp" / "llama.dll").write_bytes(b"native")
    (resources / "markitdown").mkdir()
    (resources / "markitdown" / "__init__.py").write_text("", encoding="utf-8")
    return resources


def test_empty_bundle_reports_executable_resources_and_native_dependencies(tmp_path):
    result = verify(tmp_path)
    assert any("Weavien.exe" in error for error in result)
    assert any("js/main.js" in error for error in result)
    assert any("llama_cpp" in error for error in result)
    assert any("DLL" in error for error in result)
    assert any("markitdown" in error for error in result)


def test_complete_bundle_manifest_passes(tmp_path):
    complete_bundle(tmp_path)
    assert verify(tmp_path) == []


def test_missing_runtime_resource_and_native_dll_are_rejected(tmp_path):
    resources = complete_bundle(tmp_path)
    (resources / "docs" / "AI_PROMPT_GUIDE.md").unlink()
    (resources / "llama_cpp" / "llama.dll").unlink()
    result = verify(tmp_path)
    assert any("docs/AI_PROMPT_GUIDE.md" in error for error in result)
    assert any("DLL" in error for error in result)


def test_every_collected_resource_is_required_not_only_a_sample(tmp_path):
    resources = complete_bundle(tmp_path)
    required = "js/shell/ai_dialog.js"
    assert required in RESOURCE_FILES
    (resources / required).unlink()
    assert any(required in error for error in verify(tmp_path))


def test_record_tools_and_bridge_assets_are_in_complete_manifest():
    assert "js/shell/record_tools.js" in RESOURCE_FILES
    assert "public/bridge/main.js.gz" in RESOURCE_FILES
    assert set(RESOURCE_TREES) == {"js", "css", "public", "templates"}


def test_private_user_state_and_local_model_are_rejected(tmp_path):
    resources = complete_bundle(tmp_path)
    (tmp_path / "settings.json").write_text("{}", encoding="utf-8")
    (resources / "workspace-recovery.json").write_text("{}", encoding="utf-8")
    (resources / "config" / "ai.json").write_text(
        json.dumps({"model_path": "C:/Users/developer/private.gguf"}), encoding="utf-8"
    )
    (tmp_path / "private.gguf").write_bytes(b"model")
    (resources / "config" / "ai_templates.json").write_text("[]", encoding="utf-8")
    (resources / "knowledge").mkdir()
    result = verify(tmp_path)
    assert any("settings.json" in error for error in result)
    assert any("workspace-recovery.json" in error for error in result)
    assert any("private AI config" in error for error in result)
    assert any("GGUF" in error for error in result)
    assert any("ai_templates.json" in error for error in result)
    assert any("knowledge" in error for error in result)


def test_llama_server_cannot_arrive_before_runtime_manifest(tmp_path):
    resources = complete_bundle(tmp_path)
    (resources / "llama-server.exe").write_bytes(b"premature")
    assert any("without a declared file manifest" in error for error in verify(tmp_path))


def test_bundle_symlink_guard_is_enforced_without_platform_privilege(tmp_path, monkeypatch):
    complete_bundle(tmp_path)
    marker = tmp_path / "escape-link"
    marker.write_bytes(b"not followed")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == marker or original(self))
    assert any("symbolic link" in error for error in verify(tmp_path))


def test_ai_example_must_be_clean(tmp_path):
    resources = complete_bundle(tmp_path)
    example = resources / "config" / "ai.example.json"
    example.write_text(
        json.dumps({"model_path": "D:/models/private.gguf", "api_key": "secret"}), encoding="utf-8"
    )
    result = verify(tmp_path)
    assert any("empty model_path" in error for error in result)
    assert any("secret-bearing" in error for error in result)


def test_windows_package_keeps_existing_outer_folder_contract_and_hash(tmp_path):
    bundle = tmp_path / "dist" / "Weavien"
    complete_bundle(bundle)
    archive = package(bundle, tmp_path / "release")
    assert archive.name == f"Weavien-{VERSION}-Windows-x64.zip"
    assert VERSION == "v1.0.0"
    checksum = archive.with_name(archive.name + ".sha256")
    with zipfile.ZipFile(archive) as zipped:
        assert zipped.testzip() is None
        names = zipped.namelist()
        assert names and all(name.startswith("Weavien/") for name in names)
        assert "Weavien/Weavien.exe" in names
        assert not any(name.endswith(("settings.json", "workspace-recovery.json", ".gguf")) for name in names)
    assert archive.name in checksum.read_text(encoding="utf-8")


def test_spec_collects_only_runtime_docs_and_dynamic_import_converters():
    root = Path(__file__).resolve().parents[1]
    spec = (root / "Weavien.spec").read_text(encoding="utf-8")
    assert "collect_all('markitdown')" in spec
    assert "collect_all('cairosvg')" in spec
    assert "collect_all('llama_cpp')" in spec
    assert "'docx', 'llama_cpp', 'reportlab'" in spec
    assert "('js', 'css', 'public')" in spec
    assert "('MARKDOWN_USER_GUIDE.md', 'AI_PROMPT_GUIDE.md')" in spec
    assert "'examples'" not in spec


def test_declared_runtime_resources_exist_in_source_tree():
    root = Path(__file__).resolve().parents[1]
    missing = [relative for relative in RESOURCE_FILES if not (root / relative).is_file()]
    assert missing == []
