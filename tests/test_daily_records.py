from pathlib import Path
import pytest
from runtime.bridge import RuntimeBridge
from runtime.host import HostRuntime


def make(tmp_path, workspace=True):
    host = HostRuntime(tmp_path/'app-data')
    root = tmp_path/'workspace'; root.mkdir()
    if workspace: host.set_workspace_directory(str(root))
    return RuntimeBridge(host), root


def test_monthly_date_title_and_reopen_never_overwrites(tmp_path):
    bridge, root = make(tmp_path)
    result = bridge.daily_plan_open('2026-11-15', '# stale settings plan', False)
    path = root/'daytaily'/'2026-11'/'2026-11-15.md'
    assert result['path'] == str(path)
    assert path.read_text(encoding='utf-8').splitlines()[0] == '# 2026-11-15'
    assert '默认每日工作模板' not in path.read_text(encoding='utf-8')
    path.write_text('# 2026-11-15\n\n我的工作记录', encoding='utf-8')
    bridge.daily_plan_open('2026-11-15', '# stale', False)
    bridge.daily_plan_write('2026-11-15', '# proposal must not replace file')
    assert path.read_text(encoding='utf-8').endswith('我的工作记录')
    assert bridge.daily_record_snapshot('2026-11-15')['text'] == path.read_text(encoding='utf-8')
    assert not (tmp_path/'app-data/templates/daily/records').exists()
    bridge.daily_plan_open('2026-12-01', '', False)
    assert (root/'daytaily/2026-12/2026-12-01.md').is_file()


def test_no_workspace_prompts_without_creating_data_record(tmp_path):
    bridge, root = make(tmp_path, False)
    assert bridge.daily_plan_open('2026-11-15', '', False)['needsWorkspace']
    assert bridge.daily_record_snapshot('2026-11-15')['needsWorkspace']
    assert not list(tmp_path.rglob('2026-11-15.md'))
    assert bridge.daily_plan_open('2026-11-15', '', False, 'choose')['cancelled']
    assert bridge.daily_plan_open('2026-11-15', '', False, 'save_as')['cancelled']
    assert not list(tmp_path.rglob('2026-11-15.md'))


def test_save_as_remembers_path_and_preserves_existing_file(tmp_path):
    bridge, root = make(tmp_path, False)
    target = tmp_path/'chosen.md'
    class Dialog:
        def choose_save_file(self, *args): return str(target)
    bridge.host.files.set_dialog(Dialog())
    result = bridge.daily_plan_open('2026-11-15', '', False, 'save_as')
    assert result['path'] == str(target)
    target.write_text('# 2026-11-15\n\n保存的记录', encoding='utf-8')
    assert bridge.daily_record_snapshot('2026-11-15')['text'].endswith('保存的记录')
    bridge.daily_plan_open('2026-11-15', '', False, 'save_as')
    assert target.read_text(encoding='utf-8').endswith('保存的记录')


def test_workspace_switch_has_separate_same_day_records_and_history(tmp_path):
    bridge, root = make(tmp_path)
    first = bridge.daily_plan_open('2026-11-15', '', False)['path']
    other = tmp_path/'other'; other.mkdir(); bridge.host.set_workspace_directory(str(other))
    second = bridge.daily_plan_open('2026-11-15', '', False)['path']
    assert first != second
    assert [x['path'] for x in bridge.daily_record_history()['files']] == [second]


def test_preview_is_read_only_and_rejects_bad_dates_and_symlinks(tmp_path):
    bridge, root = make(tmp_path)
    assert not bridge.daily_record_snapshot('2026-11-15')['exists']
    assert not (root/'daytaily').exists()
    assert not bridge.daily_plan_open('2026-02-30', '', False)['ok']
    assert not bridge.daily_plan_open('../escape', '', False)['ok']
    outside = tmp_path/'outside';outside.mkdir()
    try: (root/'daytaily').symlink_to(outside, target_is_directory=True)
    except OSError: pytest.skip('symlinks unavailable')
    assert not bridge.daily_plan_open('2026-11-15', '', False)['ok']
    assert not bridge.daily_record_history()['ok']
    assert not list(outside.iterdir())


def test_choose_workspace_creates_only_in_explicitly_selected_root(tmp_path):
    bridge, root = make(tmp_path, False)
    class Dialog:
        def choose_directory(self, *args): return str(root)
    bridge.host.files.set_dialog(Dialog())
    result = bridge.daily_plan_open('2026-11-15', '', False, 'choose')
    assert result['ok'] and result['created']
    assert Path(result['path']) == root/'daytaily/2026-11/2026-11-15.md'
    assert bridge.host.workspace_directory() == str(root)
