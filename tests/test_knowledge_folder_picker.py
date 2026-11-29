from runtime.bridge import RuntimeBridge


class _Files:
    def __init__(self, selected): self.selected = selected
    def choose_directory(self, initial_directory=None): return self.selected


class _Events:
    def on(self, name, handler): pass


class _Host:
    def __init__(self, selected, current):
        self.files = _Files(selected)
        self._current = current
        self.events = _Events()
    def current_directory(self): return self._current


def test_choose_knowledge_directory_does_not_switch_workspace(tmp_path):
    selected = tmp_path / "knowledge"
    selected.mkdir()
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    host = _Host(str(selected), str(workspace))
    result = RuntimeBridge(host).choose_knowledge_directory()
    assert result == {"ok": True, "directory": str(selected.resolve())}
    assert host.current_directory() == str(workspace)


def test_choose_knowledge_directory_cancel_does_not_change_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    host = _Host(None, str(workspace))
    result = RuntimeBridge(host).choose_knowledge_directory()
    assert result["ok"] and result["cancelled"]
    assert host.current_directory() == str(workspace)
