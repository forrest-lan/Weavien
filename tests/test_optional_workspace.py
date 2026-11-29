from pathlib import Path
from runtime.host import HostRuntime
from runtime.bridge import RuntimeBridge
from hosts.native_shell_api import NativeShellAPI


def test_workspace_optional_and_stable(tmp_path):
    root = tmp_path / 'app'; root.mkdir()
    target = tmp_path / 'notes'; target.mkdir()
    outside = tmp_path / 'other'; outside.mkdir()
    note = outside / 'outside.md'; note.write_text('hello', encoding='utf-8')
    host = HostRuntime(root)
    bridge = RuntimeBridge(host)
    api = NativeShellAPI(bridge)
    assert api.workspace_snapshot()['workspaceDirectory'] == ''
    host.set_workspace_directory(str(target))
    assert api.workspace_snapshot()['workspaceDirectory'] == str(target)
    host.remember_recent(str(note))
    assert host.current_directory() == str(target)
    assert api.workspace_snapshot()['workspaceDirectory'] == str(target)
    host2 = HostRuntime(root)
    assert host2.workspace_directory() == str(target)
    left = api.leave_workspace()
    assert left['ok'] and left['workspaceDirectory'] == ''
    assert note.as_posix() in [Path(p).as_posix() for p in host.recent_files()]
    assert host2.workspace_directory() == str(target)  # independent persisted snapshot
    assert HostRuntime(root).workspace_directory() == ''
    assert host.current_directory() != str(target)


def test_workspace_invalid_directory_rejected(tmp_path):
    host = HostRuntime(tmp_path)
    original = host.workspace_snapshot()
    try:
        host.set_workspace_directory(str(tmp_path / 'missing'))
    except ValueError:
        pass
    else:
        assert False, 'invalid workspace accepted'
    assert host.workspace_snapshot()['workspaceDirectory'] == original['workspaceDirectory']
