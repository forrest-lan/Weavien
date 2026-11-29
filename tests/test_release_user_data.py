from pathlib import Path
import sys

import pytest

from hosts.application_paths import VERSION, application_paths
from runtime.host import HostRuntime
from runtime.settings import DEFAULT_SETTINGS
from weavien.core.recovery import restore_workspace


def test_release_identity_matches_top_frame_source_release():
    from weavien import __version__

    assert VERSION == __version__ == "2.0"


def test_frozen_resources_and_user_data_are_separate(monkeypatch, tmp_path):
    resources = tmp_path / "portable" / "_internal"
    local = tmp_path / "LocalAppData"
    resources.mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(resources), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(local))

    root, data = application_paths(tmp_path / "source")
    assert root == resources.resolve()
    assert data == local / "Weavien"
    assert data not in (root, *root.parents)


def test_frozen_startup_requires_explicit_writable_windows_location(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "_internal"), raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    with pytest.raises(RuntimeError, match="LOCALAPPDATA"):
        application_paths(tmp_path / "source")


def test_clean_user_data_starts_with_defaults_and_no_developer_recovery(tmp_path):
    data = tmp_path / "LocalAppData" / "Weavien"
    runtime = HostRuntime(data)
    workspace = restore_workspace(data / "workspace-recovery.json")

    assert runtime.settings.snapshot() == DEFAULT_SETTINGS
    assert runtime.ai.config_snapshot()["config"]["model_path"] == ""
    assert runtime.recent_files() == []
    assert workspace.snapshot("main").text == ""
    assert workspace.snapshot("main").path is None
    assert not (data / "settings.json").exists()
    assert not (data / "config" / "ai.json").exists()
