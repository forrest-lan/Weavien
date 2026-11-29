from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from runtime import HostRuntime
from weavien.ofes.knowledge_unit import main


def _response(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_cli_uses_saved_workspace_and_waits_for_real_note_index(tmp_path, capsys):
    user_data = tmp_path / "app-data"
    workspace = tmp_path / "workspace"
    user_data.mkdir()
    workspace.mkdir()
    source = workspace / "weavien.md"
    source.write_text(
        "# Weavien\n\nWeavien is a Markdown-first personal workspace for local knowledge.\n",
        encoding="utf-8",
    )
    host = HostRuntime(user_data)
    host.set_workspace_directory(str(workspace))
    host.ai.shutdown()

    with patch("hosts.application_paths.application_paths", return_value=(tmp_path, user_data)):
        exit_code = main(["Weavien", "--mode", "mixed", "--limit", "8"])

    result = _response(capsys)
    assert exit_code == 0
    assert (result["execution_status"], result["result_status"], result["health_status"]) == (
        "completed", "matched", "healthy"), result
    assert result["citations"] and result["citations"][0]["path"] == str(source)
    assert result["bootstrap"]["workspace"] == str(workspace)
    assert result["bootstrap"]["noteSourceCount"] == 1
    assert result["bootstrap"]["pending"] == 0
    assert result["bootstrap"]["knowledgeDatabase"] == str(
        (user_data / "knowledge" / "knowledge.sqlite3").resolve())


def test_cli_no_match_is_completed_and_healthy(tmp_path, capsys):
    user_data = tmp_path / "app-data"
    workspace = tmp_path / "workspace"
    user_data.mkdir()
    workspace.mkdir()
    (workspace / "weavien.md").write_text("# Weavien\n\nMarkdown workspace.\n", encoding="utf-8")

    with patch("hosts.application_paths.application_paths", return_value=(tmp_path, user_data)):
        exit_code = main([
            "nonexistent-topic-xyz-987654", "--workspace", str(workspace), "--mode", "mixed"])

    result = _response(capsys)
    assert exit_code == 0
    assert (result["execution_status"], result["result_status"], result["health_status"]) == (
        "completed", "no_match", "healthy")


def test_cli_reports_workspace_not_configured_without_scanning_app_root(tmp_path, capsys):
    user_data = tmp_path / "app-data"
    user_data.mkdir()
    (tmp_path / "must-not-be-indexed.md").write_text("Weavien secret marker", encoding="utf-8")

    with patch("hosts.application_paths.application_paths", return_value=(tmp_path, user_data)):
        exit_code = main(["Weavien"])

    result = _response(capsys)
    assert exit_code == 2
    assert result["diagnostics"]["code"] == "workspace_not_configured"
    assert result["bootstrap"]["workspace"] == ""
    assert not (user_data / "knowledge").exists()


def test_cli_rejects_missing_explicit_workspace(tmp_path, capsys):
    user_data = tmp_path / "app-data"
    user_data.mkdir()
    missing = tmp_path / "missing"

    with patch("hosts.application_paths.application_paths", return_value=(tmp_path, user_data)):
        exit_code = main(["Weavien", "--workspace", str(missing)])

    result = _response(capsys)
    assert exit_code == 2
    assert result["diagnostics"]["code"] == "workspace_not_found"
    assert result["diagnostics"]["detail"] == str(missing.resolve())
    assert not (user_data / "knowledge").exists()


def test_explicit_workspace_does_not_replace_saved_workspace(tmp_path, capsys):
    user_data = tmp_path / "app-data"
    saved = tmp_path / "saved"
    explicit = tmp_path / "explicit"
    user_data.mkdir()
    saved.mkdir()
    explicit.mkdir()
    (explicit / "only-here.md").write_text(
        "# Explicit Workspace\n\nWeavien explicit workspace evidence is only stored here.\n",
        encoding="utf-8",
    )
    host = HostRuntime(user_data)
    host.set_workspace_directory(str(saved))
    host.ai.shutdown()

    with patch("hosts.application_paths.application_paths", return_value=(tmp_path, user_data)):
        exit_code = main([
            "Weavien", "--workspace", str(explicit), "--mode", "notes"])

    result = _response(capsys)
    reloaded = HostRuntime(user_data)
    try:
        assert exit_code == 0
        assert result["result_status"] == "matched", result
        assert all(Path(item["path"]).is_relative_to(explicit) for item in result["citations"])
        assert reloaded.workspace_directory() == str(saved.resolve())
    finally:
        reloaded.ai.shutdown()
