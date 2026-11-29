"""Built-in AI templates act as editable, restorable examples."""
import json
import tempfile
import unittest
from pathlib import Path

from services.ai.context import AIContext
from services.ai.templates import PromptTemplateManager


class BuiltinTemplateEditingTests(unittest.TestCase):
    def test_override_reload_render_restore(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'templates.json'
            manager = PromptTemplateManager(path)
            base = next(t for t in manager.list() if t['id'] == 'concise')
            self.assertTrue(base['builtin'])
            self.assertFalse(base['customized'])
            edited = dict(base, prompt='只精简选中的文字：{{selection}}', without_selection='')
            manager.save(edited)
            self.assertEqual(len([x for x in manager.list() if x['id'] == 'concise']), 1)
            self.assertTrue(next(t for t in manager.list() if t['id'] == 'concise')['customized'])
            loaded = PromptTemplateManager(path)
            self.assertEqual(loaded.get('concise').prompt, edited['prompt'])
            self.assertEqual(loaded.get('concise').system, manager.get('official_polish').system)
            msg = loaded.render('concise', AIContext(selection='这是选区', document='这是全文'), scope='selection')
            self.assertIn('这是选区', msg[1]['content'])
            self.assertNotIn('这是全文', msg[1]['content'])
            self.assertTrue(loaded.delete('concise'))
            self.assertFalse(loaded.delete('concise'))
            self.assertEqual(loaded.get('concise').prompt, base['prompt'])
            self.assertEqual(json.loads(path.read_text(encoding='utf8')), [])

    def test_existing_custom_template_survives(self):
        with tempfile.TemporaryDirectory() as d:
            manager = PromptTemplateManager(Path(d) / 'templates.json')
            custom = manager.save({'name': '自用模板', 'prompt': '{{selection}}', 'scope': 'selection'})
            self.assertFalse(custom.get('builtin'))
            self.assertEqual(manager.get(custom['id']).name, '自用模板')
            self.assertTrue(manager.delete(custom['id']))


if __name__ == '__main__':
    unittest.main()
