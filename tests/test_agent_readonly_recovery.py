"""Regression: local model emits prose instead of native tool_calls."""
import asyncio
from types import SimpleNamespace

import pytest

from services.ai.agent_runner import AgentRunner


class Model:
    def __init__(self, second='可从文档确认 Weavien 是 Markdown 工作台 [N1]'):
        self.second = second
        self.calls = 0

    def complete_with_tools(self, messages, *, tools, **kwargs):
        self.calls += 1
        if self.calls == 1:
            return {'choices': [{'message': {'content': '没有使用工具的直接回答'}}]}
        assert '只读检索工具已由可信宿主实际执行' in messages[-2]['content']
        assert 'N1' in messages[-1]['content'] if '未找到' not in self.second else True
        return {'choices': [{'message': {'content': self.second}}]}


class Plugins:
    def __init__(self, cited=True, error=None):
        self.cited = cited
        self.error = error
        self.executed = []
        self.tools = {
            'notes.search': SimpleNamespace(
                side_effects=False, permissions=('notes.read',),
                description='Search workspace notes',
                parameters={'type': 'object'}, binding='none'),
            'notes.delete': SimpleNamespace(
                side_effects=True, permissions=('notes.write',),
                description='Forbidden write', parameters={}, binding='none'),
        }

    def contributions(self, kind):
        return self.tools

    def contribution(self, kind, identifier):
        return self.tools[identifier]

    async def invoke_tool(self, identifier, args, **kwargs):
        self.executed.append((identifier, args, kwargs))
        assert identifier == 'notes.search'
        assert args['query'] == 'weavien是什么'
        assert kwargs['confirmed'] is False
        assert 'notes.write' not in kwargs['grants']
        if self.error:
            return {'ok': False, 'error': self.error}
        return {'ok': True, 'result': {'citations': ([{
            'sourceKind': 'note', 'path': '/authorized/note.md',
            'title': 'Weavien', 'snippet': 'Weavien 是 Markdown 工作台',
        }] if self.cited else [])}}


def test_model_without_tool_calls_runs_real_readonly_search():
    model, plugins = Model(), Plugins()
    result = asyncio.run(AgentRunner(model, plugins, lambda *a: None).run('weavien是什么', retrieval_mode='notes'))
    assert result['toolCalls'] == 1
    assert result['retrievalStatus'] == 'matched'
    assert result['citations'][0]['path'] == '/authorized/note.md'
    assert result['citations'][0]['citationId'] == 'N1'
    assert model.calls == 2


def test_no_match_does_not_ask_model_to_invent_answer():
    model, plugins = Model(), Plugins(cited=False)
    result = asyncio.run(AgentRunner(model, plugins, lambda *a: None).run('weavien是什么', retrieval_mode='notes'))
    assert result['retrievalStatus'] == 'no_match'
    assert result['citations'] == []
    assert model.calls == 1


def test_search_failure_is_not_marked_as_success():
    model, plugins = Model(), Plugins(error='knowledge_index_unavailable')
    with pytest.raises(ValueError, match='agent_tool_failed:knowledge_index_unavailable'):
        asyncio.run(AgentRunner(model, plugins, lambda *a: None).run('weavien是什么', retrieval_mode='notes'))
    assert model.calls == 1


def test_model_cannot_create_fake_citations():
    model = Model(second='凭空引用 [K9]')
    with pytest.raises(ValueError, match='agent_invalid_citation'):
        asyncio.run(AgentRunner(model, Plugins(), lambda *a: None).run('weavien是什么', retrieval_mode='notes'))


def test_native_tool_path_rejects_fake_citations_and_reports_empty_search():
    class NativeModel:
        def __init__(self, final):
            self.calls = 0
            self.final = final

        def complete_with_tools(self, messages, *, tools, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return {'choices': [{'message': {'tool_calls': [{'id': 'call-1', 'function': {
                    'name': 'tool_notes_search',
                    'arguments': '{"query":"weavien是什么","limit":6}',
                }}]}}]}
            return {'choices': [{'message': {'content': self.final}}]}

    with pytest.raises(ValueError, match='agent_invalid_citation'):
        asyncio.run(AgentRunner(NativeModel('伪造来源 [K99]'), Plugins(), lambda *a: None)
                    .run('weavien是什么', retrieval_mode='notes'))

    result = asyncio.run(AgentRunner(NativeModel('模型声称有答案'), Plugins(cited=False), lambda *a: None)
                         .run('weavien是什么', retrieval_mode='notes'))
    assert result['retrievalStatus'] == 'no_match'
    assert result['citations'] == []


def test_citation_without_real_path_and_snippet_is_not_accepted():
    plugins = Plugins()

    async def incomplete(identifier, args, **kwargs):
        return {'ok': True, 'result': {'citations': [{'sourceKind': 'note', 'title': 'missing evidence'}]}}

    plugins.invoke_tool = incomplete
    result = asyncio.run(AgentRunner(Model(), plugins, lambda *a: None)
                         .run('weavien是什么', retrieval_mode='notes'))
    assert result['retrievalStatus'] == 'no_match'
    assert result['citations'] == []
