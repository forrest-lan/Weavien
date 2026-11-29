import unittest
from services.ai.templates import PromptTemplateManager
from services.ai.context import AIContext

class OfficialWritingTemplateTests(unittest.TestCase):
    def test_tasks_and_scope_contract(self):
        manager=PromptTemplateManager()
        context=AIContext(selection='仅选中这一句工作要求。', nearby='未选中的附近段落。', document='未选中的全文材料。')
        expected={'official_draft':'reference','official_expand':'replace','official_continue':'insert',
                  'official_concise':'replace','official_outline':'reference'}
        for key, mode in expected.items():
            with self.subTest(key=key):
                item=manager.get(key)
                self.assertEqual(item.result_mode,mode)
                text=manager.render(key,context,scope='selection')[1]['content']
                self.assertIn(context.selection,text)
                self.assertNotIn(context.document,text)
                self.assertNotIn(context.nearby,text)
    def test_no_retrieval_in_editing(self):
        manager=PromptTemplateManager()
        context=AIContext(selection='要求', references=({'snippet':'不相关引用'},), retrieval_requested=True)
        for key in ('official_expand','official_continue','official_concise'):
            self.assertNotIn('不相关引用',str(manager.render(key,context,scope='selection')))

if __name__=='__main__': unittest.main()
