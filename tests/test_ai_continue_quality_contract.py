"""Continuation task should ask for substantial new text, not a rewrite."""
import tempfile
import unittest
from pathlib import Path

from services.ai.context import AIContext
from services.ai.templates import PromptTemplateManager
from services.ai.prompts import CONTINUE_SYSTEM_PROMPT


class ContinueQualityContract(unittest.TestCase):
    def test_selection_uses_its_ending_as_anchor_with_nonrewrite_system(self):
        context = AIContext(selection='首先论证系统的物理约束。', nearby='邻近段落不得出现。', document='全文不得出现。')
        messages = PromptTemplateManager().render('continue', context, scope='selection')
        joined = '\n'.join(m['content'] for m in messages)
        self.assertEqual(messages[0]['content'], CONTINUE_SYSTEM_PROMPT)
        self.assertIn(context.selection, joined)
        self.assertNotIn(context.nearby, joined)
        self.assertNotIn(context.document, joined)
        self.assertIn('默认写两个自然段', joined)
        self.assertIn('禁止复述', joined)
        self.assertIn('新增正文', joined)

    def test_full_document_still_uses_only_explicit_document(self):
        context = AIContext(selection='选区', document='全文结尾。')
        msgs = PromptTemplateManager().render('continue', context, scope='document')
        self.assertIn('全文结尾。', msgs[1]['content'])
        self.assertNotIn('选区', msgs[1]['content'])

    def test_user_override_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'templates.json'
            manager = PromptTemplateManager(path)
            original = manager.get('continue')
            self.assertEqual(original.result_mode, 'insert')
            values = original.public_dict()
            values.update(prompt='本人自己的续写规则：{{selection}}', scope='selection', result_mode='insert')
            manager.save(values)
            restored = PromptTemplateManager(path).get('continue')
            self.assertEqual(restored.prompt, values['prompt'])


if __name__ == '__main__':
    unittest.main()
