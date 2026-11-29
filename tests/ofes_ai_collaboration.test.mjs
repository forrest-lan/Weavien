import test from 'node:test';
import assert from 'node:assert/strict';
import {
  collaborationArtifacts,
  collaborationErrorMessage,
  shouldUseOFESCollaboration,
} from '../js/ofes/ai_collaboration.js';

test('single writing actions stay on the direct AI path', () => {
  assert.equal(shouldUseOFESCollaboration('润色当前选区'), false);
  assert.equal(shouldUseOFESCollaboration('把这段话写得更简洁', { mode: 'direct' }), false);
});

test('complex evidence tasks select composition while the user can override it', () => {
  const goal = '检索知识库中的真实来源，分析不同观点，然后撰写带引用的研究摘要';
  assert.equal(shouldUseOFESCollaboration(goal), true);
  assert.equal(shouldUseOFESCollaboration(goal, { mode: 'direct' }), false);
  assert.equal(shouldUseOFESCollaboration('任意任务', { mode: 'ofes' }), true);
});

test('known composition failures retain actionable diagnostics', () => {
  assert.match(collaborationErrorMessage('knowledge_sources_empty'), /知识索引/);
  assert.match(collaborationErrorMessage('knowledge_scope_unavailable'), /Workspace/);
  assert.match(collaborationErrorMessage('knowledge_index_empty'), /索引为空/);
  assert.match(collaborationErrorMessage('knowledge_no_match'), /没有找到/);
  assert.match(collaborationErrorMessage('ai_provider_unavailable'), /AI 设置/);
  assert.match(collaborationErrorMessage('ai_model_not_loaded'), /模型/);
  assert.match(collaborationErrorMessage('ai_analysis_invalid_json'), /结构/);
  assert.match(collaborationErrorMessage('composition_execution_failed:unit.ai:ai.analyse'), /unit\.ai/);
});

test('final artifact and real sources come from the presentation contract', () => {
  const artifacts = collaborationArtifacts({
    execution: { outputs: { writer: { document: { markdown: '# Result' } } } },
    data_sources: [{ title: 'Evidence', path: 'notes/evidence.md' }],
  });
  assert.equal(artifacts.markdown, '# Result');
  assert.deepEqual(artifacts.sources, [{ title: 'Evidence', path: 'notes/evidence.md' }]);
});
