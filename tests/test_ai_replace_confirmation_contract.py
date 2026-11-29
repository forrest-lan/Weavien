"""Guard the writing-first AI replacement confirmation contract."""
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'js' / 'shell' / 'ai_dialog.js'


def test_replace_shows_original_and_revised_preview_before_transaction():
    source = SOURCE.read_text(encoding='utf-8')
    begin = source.index('function applyResult(mode)')
    end = source.index('function parseInsertTarget(', begin)
    body = source[begin:end]
    assert 'if (mode === "replace") {' in body
    assert '原文：${preview(originalPreview)}' in body
    assert '修改后：${preview(lastResult)}' in body
    assert 'if (!window.confirm(message)) return;' in body
    assert body.index('if (!window.confirm(message)) return;') < body.index('editor.applyChanges(')
    assert 'range = validateApplication("replace");' in body
    assert body.index('range = validateApplication("replace");') < body.index('editor.applyChanges(')
