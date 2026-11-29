from pathlib import Path
import pytest
from runtime.host import HostRuntime
from runtime.bridge import RuntimeBridge
from hosts.native_shell_api import NativeShellAPI


def test_capsule_requires_workspace_and_appends_without_overwrite(tmp_path):
    root = tmp_path / 'app'; root.mkdir()
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    api = NativeShellAPI(RuntimeBridge(HostRuntime(root)))
    assert api.append_note_capsule('first')['needsWorkspace'] is True
    assert not (root / '笔记胶囊.md').exists()
    api._bridge.host.set_workspace_directory(str(workspace))
    assert api.append_note_capsule('') ['ok'] is False
    first = api.append_note_capsule('第一条')
    assert first['ok'] and Path(first['path']) == workspace / '笔记胶囊.md'
    before = (workspace / '笔记胶囊.md').read_bytes()
    second = api.append_note_capsule('第二条\n- [ ] 一项待办')
    after = (workspace / '笔记胶囊.md').read_bytes()
    assert second['ok'] and after.startswith(before)
    assert after.decode('utf-8').count('## 20') == 2
    assert '第二条\n- [ ] 一项待办' in after.decode('utf-8')


def test_capsule_does_not_follow_existing_symlink(tmp_path):
    root = tmp_path / 'app'; root.mkdir()
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    target = tmp_path / 'external.md'; target.write_text('safe', encoding='utf-8')
    try:
        (workspace / '笔记胶囊.md').symlink_to(target)
    except OSError as error:
        pytest.skip(f'symlink creation is unavailable: {error}')
    api = NativeShellAPI(RuntimeBridge(HostRuntime(root)))
    api._bridge.host.set_workspace_directory(str(workspace))
    assert not api.append_note_capsule('wrong')['ok']
    assert target.read_text(encoding='utf-8') == 'safe'
