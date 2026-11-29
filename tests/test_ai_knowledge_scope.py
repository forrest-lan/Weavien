"""Regression: knowledge questions may not silently search only notes."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from services.ai.agent_runner import AgentRunner


class Plugins:
    def __init__(self):
        self.tools = {
            'notes.search': SimpleNamespace(side_effects=False, permissions=('notes.read',), description='notes', parameters={}),
            'knowledge.search': SimpleNamespace(side_effects=False, permissions=('knowledge.read',), description='knowledge', parameters={}),
        }

    def contributions(self, kind):
        assert kind == 'tools'
        return self.tools

    def contribution(self, kind, identifier):
        return self.tools[identifier]


class Model:
    def __init__(self):
        self.names = None
        self.request_ids = []

    def complete_with_tools(self, messages, tools, cancelled=lambda: False, request_id=None):
        assert not cancelled()
        self.names = [tool['function']['name'] for tool in tools]
        self.request_ids.append(request_id)
        return {'choices': [{'message': {'content': 'No tool call'}}]}


@pytest.mark.parametrize('mode, expected', [
    ('notes', ['tool_notes_search']),
    ('knowledge', ['tool_knowledge_search']),
    ('mixed', ['tool_knowledge_search', 'tool_notes_search']),
])
def test_agent_only_sees_requested_search_scope(mode, expected):
    model = Model()
    runner = AgentRunner(model, Plugins(), lambda *args: None)
    with pytest.raises(ValueError, match='agent_tool_not_used'):
        asyncio.run(runner.run('Define electromagnetic radiation', retrieval_mode=mode))
    assert model.names == expected
    assert len(model.request_ids) == 1 and model.request_ids[0]


def test_explicit_knowledge_instruction_overrides_default_notes_in_ui():
    js = (Path(__file__).resolve().parents[1] / 'js/shell/ai_dialog.js').read_text(encoding='utf-8')
    assert 'explicitKnowledge' in js
    assert "? 'knowledge' : retrievalSelect.value" in js
    assert 'retrieval: { mode: effectiveRetrieval, limit: 6 }' in js


def test_bridge_passes_retrieval_mode_into_agent():
    src = (Path(__file__).resolve().parents[1] / 'runtime/bridge.py').read_text(encoding='utf-8')
    assert 'retrieval_mode=retrieval_mode' in src
