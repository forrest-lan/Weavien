from pathlib import Path
from unittest.mock import patch

import pytest
from runtime.files import FileSystemService
from runtime.host import HostRuntime
from runtime.bridge import RuntimeBridge
from weavien.core.workspace import DocumentWorkspace
from weavien.contracts import CommitRequest, Mutation

@pytest.fixture
def fs(tmp_path):
    root = tmp_path / 'notes'; root.mkdir()
    return FileSystemService(), root


def test_children_include_empty_folders_and_all_files_without_flattening(fs):
    service, root = fs
    (root/'Empty').mkdir(); (root/'B').mkdir()
    (root/'B'/'nested.md').write_text('nested')
    (root/'a.png').write_bytes(b'image')
    entries = service.workspace_children(str(root))['entries']
    assert [e['name'] for e in entries] == ['B', 'Empty', 'a.png']
    assert not entries[-1]['editable']
    assert service.workspace_children(str(root), str(root/'Empty'))['entries'] == []


@pytest.mark.parametrize('name', ['../escape', 'a/b', 'a\\b', 'NUL', 'CON.txt', 'bad:', '..', 'bad.'])
def test_invalid_windows_names_cannot_create(fs, name):
    service, root = fs
    with pytest.raises(ValueError): service.workspace_create(str(root), str(root), name, 'directory')


def test_nested_create_rename_move_preserves_contents(fs):
    service, root = fs
    a = Path(service.workspace_create(str(root), str(root), 'A', 'directory')['path'])
    b = root/'B'; b.mkdir()
    note = Path(service.workspace_create(str(root), str(a), 'draft', 'file')['path'])
    note.write_text('unsurprising')
    renamed = service.workspace_rename(str(root), str(a), 'Project')
    moved = service.workspace_move(str(root), renamed['path'], str(b))
    assert (Path(moved['path'])/'draft.md').read_text() == 'unsurprising'
    assert not a.exists()
    with pytest.raises(ValueError): service.workspace_move(str(root), str(b), moved['path'])


def test_no_overwrite_root_or_outside_operations(fs, tmp_path):
    service, root = fs
    a = root/'a.txt'; a.write_text('A'); b = root/'b.txt'; b.write_text('B')
    with pytest.raises(FileExistsError): service.workspace_rename(str(root), str(a), 'b.txt')
    assert a.read_text() == 'A' and b.read_text() == 'B'
    with pytest.raises(ValueError): service.workspace_rename(str(root), str(root), 'new')
    outside = tmp_path/'outside'; outside.mkdir()
    with pytest.raises(ValueError): service.workspace_move(str(root), str(a), str(outside))


def test_symlink_escape_is_not_listed_or_mutated(fs, tmp_path):
    service, root = fs
    outside = tmp_path/'outside'; outside.mkdir()
    try:
        (root/'alias').symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, 'winerror', None) == 1314:
            pytest.skip('Windows symlink privilege is unavailable')
        raise
    assert not service.workspace_children(str(root))['entries']
    with pytest.raises(ValueError): service.workspace_create(str(root), str(root/'alias'), 'bad', 'directory')


def test_trash_uses_system_adapter_and_failure_never_unlinks(fs):
    service, root = fs
    p = root/'keep.md'; p.write_text('keep')
    with patch('send2trash.send2trash', side_effect=OSError('unavailable')):
        with pytest.raises(OSError): service.workspace_trash(str(root), str(p))
    assert p.read_text() == 'keep'
    with patch('send2trash.send2trash') as trash:
        assert service.workspace_trash(str(root), str(p))['trashed']
        trash.assert_called_once_with(str(p))


def test_add_copies_selected_file_and_rejects_overwrite(fs, tmp_path):
    service, root = fs
    source = tmp_path/'outside.pdf'; source.write_bytes(b'pdf')
    with patch.object(service, 'choose_open_path', return_value=str(source)):
        result = service.workspace_add_file(str(root), str(root))
        assert Path(result['path']).read_bytes() == source.read_bytes()
        with pytest.raises(FileExistsError): service.workspace_add_file(str(root), str(root))
    assert source.exists()


def test_bridge_requires_workspace_and_preserves_recent_order(tmp_path):
    app = tmp_path/'app'; app.mkdir(); root = tmp_path/'notes'; root.mkdir()
    folder = root/'folder'; folder.mkdir(); note = folder/'n.md'; note.write_text('x')
    host = HostRuntime(app); bridge = RuntimeBridge(host)
    assert not bridge.workspace_operation('create_directory', str(root), 'no')['ok']
    host.set_workspace_directory(str(root)); host.remember_recent(str(note))
    result = bridge.workspace_operation('rename', str(folder), 'renamed')
    assert result['ok']
    assert host.recent_files() == [str(root/'renamed'/'n.md')]


def test_open_descendants_relocate_without_losing_unsaved_edits_or_identity(tmp_path):
    old = tmp_path/'old'; new = tmp_path/'new'
    workspace = DocumentWorkspace('hello', path=str(old/'draft.md'))
    initial = workspace.snapshot()
    assert workspace.commit(CommitRequest(document_id=initial.document_id,
        base_revision=initial.revision, mutations=(Mutation.replace(0, 5, 'local edits'),), origin='test')).ok
    before = workspace.snapshot()
    sibling = workspace.new_document('sibling', path=str(tmp_path/'old-other'/'stay.md'))
    active = workspace.active_document_id
    changed = workspace.relocate_paths(str(old), str(new))
    assert len(changed) == 1
    updated = workspace.snapshot(initial.document_id)
    assert updated.path == str(new/'draft.md')
    assert updated.text == before.text
    assert updated.revision == before.revision and updated.saved_revision == before.saved_revision
    assert updated.dirty and updated.document_id == before.document_id
    assert workspace.snapshot(sibling.document_id).path == sibling.path
    assert workspace.active_document_id == active
    reopened, existing = workspace.open_document(updated.text, path=updated.path)
    assert existing and reopened.document_id == before.document_id


def test_source_archive_excludes_only_root_knowledge_data(tmp_path):
    import importlib.util
    import zipfile
    spec = importlib.util.spec_from_file_location('source_packager', Path(__file__).parents[1]/'tools/package_source_release.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    root = tmp_path/'repo'; root.mkdir()
    for name in ['app.py', 'services/knowledge/__init__.py', 'services/knowledge/rag_service.py',
                 'services/knowledge/local_knowledge.py',
                 'services/knowledge/retrieval_quality.py',
                 'services/knowledge/source_registry.py',
                 'runtime/note_space.py', 'weavien/product_plugins/rag_knowledge.py',
                 'weavien/ofes/knowledge_unit.py', 'tools/run_knowledge_unit.py',
                 'tools/verify_knowledge_unit_standalone.py',
                 'config/ai.example.json', 'config/ai.json', 'index.html', 'knowledge/user.sqlite3',
                 'settings.json', 'workspace-recovery.json', 'plugin-settings.json',
                 'config/ai_templates.json', 'private.gguf', 'previous-source.zip']:
        p=root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('')
    for name in ['docs/.weavien/workspace.json', 'weavien/.weavien/workspace.json',
                 'docs/release-notes.md', 'weavien/__init__.py']:
        p=root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('source')
    archive = module.package_source(root, tmp_path/'source.zip')
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        assert 'services/knowledge/rag_service.py' in names
        assert 'docs/release-notes.md' in names
        assert 'weavien/__init__.py' in names
        assert not any('.weavien' in Path(name).parts for name in names)
        assert 'knowledge/user.sqlite3' not in names
        assert 'config/ai.json' not in names
        assert 'settings.json' not in names
        assert 'workspace-recovery.json' not in names
        assert 'plugin-settings.json' not in names
        assert 'private.gguf' not in names
        assert 'previous-source.zip' not in names


def test_real_source_packager_requires_complete_knowledge_runtime():
    import importlib.util
    import zipfile
    project = Path(__file__).parents[1]
    spec = importlib.util.spec_from_file_location(
        'source_packager_real', project / 'tools/package_source_release.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    archive = module.package_source(project, project / '_tmp_knowledge_package_test.zip')
    try:
        with zipfile.ZipFile(archive) as zipped:
            names = set(zipped.namelist())
            expected = {
                'services/knowledge/__init__.py',
                'services/knowledge/local_knowledge.py',
                'services/knowledge/rag_service.py',
                'services/knowledge/retrieval_quality.py',
                'services/knowledge/source_registry.py',
                'weavien/ofes/knowledge_unit.py',
                'tools/run_knowledge_unit.py',
                'tools/verify_knowledge_unit_standalone.py',
            }
            assert expected <= names
            assert not any(name.startswith('knowledge/') for name in names)
            assert not any('.weavien' in Path(name).parts for name in names)
    finally:
        archive.unlink(missing_ok=True)

@pytest.mark.parametrize('alias', ['dot', 'parent', 'case'])
def test_workspace_open_reuses_normalized_path(tmp_path, alias):
    original = tmp_path / 'Folder' / 'note.md'
    original.parent.mkdir()
    original.write_text('first')
    workspace = DocumentWorkspace('first', path=str(original))
    if alias == 'dot':
        candidate = str(original.parent / '.' / original.name)
    elif alias == 'parent':
        candidate = str(original.parent / 'unused' / '..' / original.name)
    else:
        candidate = str(original).upper()
    reopened, reused = workspace.open_document('stale input', path=candidate)
    assert reused
    assert reopened.document_id == workspace.snapshots()[0].document_id
    assert reopened.text == 'first'
