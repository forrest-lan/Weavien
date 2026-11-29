"""Note Agent tools are read-only and confined to the chosen workspace."""
from pathlib import Path
from types import SimpleNamespace
import pytest

from runtime.note_space import NoteSpaceProvider
from services.ai.agent_runner import AgentRunner


def provider(root):
    host = SimpleNamespace(settings=SimpleNamespace(get=lambda key: str(root)))
    return NoteSpaceProvider(host)


def test_read_note_and_explicit_tasks(tmp_path):
    (tmp_path / '笔记胶囊.md').write_text('# 速记\n- [ ] 处理方案\n- [x] 已完成\n', encoding='utf-8')
    notes = provider(tmp_path)
    assert notes.read_note('笔记胶囊.md')['path'] == str((tmp_path / '笔记胶囊.md').resolve())
    tasks = notes.extract_tasks('笔记胶囊.md')['tasks']
    assert len(tasks) == 2 and tasks[0] == {'line': 2, 'done': False, 'text': '处理方案'}
    assert tasks[1]['done'] is True


def test_note_paths_cannot_escape_workspace(tmp_path):
    root = tmp_path / 'space'
    root.mkdir()
    outside = tmp_path / 'outside.md'
    outside.write_text('private', encoding='utf-8')
    notes = provider(root)
    for name in ('../outside.md', str(outside)):
        with pytest.raises(PermissionError):
            notes.read_note(name)
    link = root / 'alias.md'
    try:
        link.symlink_to(outside)
    except OSError:
        return
    with pytest.raises(PermissionError):
        notes.read_note(str(link))


def test_note_read_rejects_oversized_and_non_notes(tmp_path):
    (tmp_path / 'huge.md').write_bytes(b'x' * 512001)
    (tmp_path / 'data.json').write_text('{}', encoding='utf-8')
    notes = provider(tmp_path)
    with pytest.raises(ValueError): notes.read_note('huge.md')
    with pytest.raises(PermissionError): notes.read_note('data.json')


def test_agent_whitelist_never_exposes_writer():
    class Tool:
        def __init__(self, side_effects=False, permissions=('notes.read',)):
            self.side_effects = side_effects
            self.permissions = permissions
            self.description = 'tool'
            self.parameters = {'type': 'object'}
    class Plugins:
        def __init__(self):
            self.tools = {'notes.search': Tool(), 'notes.read': Tool(), 'notes.extract_tasks': Tool(),
                          'notes.delete': Tool(True, ('notes.write',))}
        def contributions(self, kind): return self.tools
        def contribution(self, kind, identifier): return self.tools[identifier]
    class AI:
        def complete_with_tools(self, messages, tools, **kwargs):
            names = {x['function']['name'] for x in tools}
            assert 'tool_notes_read' in names
            assert 'tool_notes_extract_tasks' in names
            assert 'tool_notes_delete' not in names
            return {'choices': [{'message': {'content': 'nothing'}}]}
    import asyncio
    with pytest.raises(ValueError, match='agent_tool_not_used'):
        asyncio.run(AgentRunner(AI(), Plugins(), lambda *args: None).run('整理笔记', retrieval_mode='notes'))


def test_agent_read_tool_yields_real_source_citation(tmp_path):
    import asyncio
    from weavien.core.plugin_runtime import AgentTool
    from runtime.host import HostRuntime
    from runtime.note_space import NoteSpaceProvider

    root = tmp_path / 'user'; root.mkdir()
    note = tmp_path / 'notes'; note.mkdir()
    (note / 'daily.md').write_text('- [ ] 准备会议', encoding='utf-8')
    host = HostRuntime(root)
    host.set_workspace_directory(str(note))
    space = NoteSpaceProvider(host)
    tool = AgentTool(id='notes.read', name='read', description='Read note',
        parameters={'type': 'object', 'properties': {'path': {'type': 'string'}},
                    'required': ['path'], 'additionalProperties': False},
        handler=lambda args, _binding: space.read_note(args['path']),
        permissions=('notes.read',))

    class Plugins:
        def contributions(self, kind): return {'notes.read': 'plugin'}
        def contribution(self, kind, name): return tool
        async def invoke_tool(self, key, args, **kwargs):
            assert kwargs['confirmed'] is False
            return {'ok': True, 'result': tool.handler(args, None)}
    class AI:
        def __init__(self): self.count = 0
        def complete_with_tools(self, messages, tools, **kwargs):
            self.count += 1
            if self.count == 1:
                return {'choices': [{'message': {'tool_calls': [{'id': '1', 'function': {
                    'name': 'tool_notes_read', 'arguments': '{"path":"daily.md"}'}}]}}]}
            assert '[N1]' not in messages[-1]['content']
            assert '"citationId": "N1"' in messages[-1]['content']
            return {'choices': [{'message': {'content': '会议准备未完成 [N1]'}}]}

    result = asyncio.run(AgentRunner(AI(), Plugins(), lambda *args: None).run('读一下 daily.md', retrieval_mode='notes'))
    assert result['text'] == '会议准备未完成 [N1]'
    assert result['citations'][0]['path'] == str((note / 'daily.md').resolve())
