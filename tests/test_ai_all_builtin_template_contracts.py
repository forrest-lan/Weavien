"""Contract coverage for every shipped AI prompt template and both scopes."""
import unittest

from services.ai.context import AIContext
from services.ai.templates import BUILTIN_TEMPLATES, PromptTemplateManager
from services.ai.prompts import REWRITE_TASKS, build_rewrite_messages


class AllBuiltinTemplateContracts(unittest.TestCase):
    def setUp(self):
        self.manager = PromptTemplateManager()
        self.context = AIContext(
            selection="【选区目标】要处理的选区正文。",
            nearby="【附近背景】不得作为改写目标。",
            document="【全文目标】当前文档的完整测试正文。",
        )

    def test_every_builtin_has_name_prompt_and_supported_output_mode(self):
        templates = self.manager.list()
        self.assertEqual({item["id"] for item in templates if item["builtin"]}, set(BUILTIN_TEMPLATES))
        for template_id in BUILTIN_TEMPLATES:
            with self.subTest(template=template_id):
                template = self.manager.get(template_id)
                self.assertTrue(template.name.strip())
                self.assertTrue(template.prompt.strip())
                self.assertIn(template.result_mode, {"replace", "insert", "reference"})

    def test_selection_scope_never_leaks_full_document_as_target(self):
        for template_id in BUILTIN_TEMPLATES:
            with self.subTest(template=template_id):
                messages = self.manager.render(template_id, self.context, instruction="【补充要求】保持事实准确", scope="selection")
                combined = "\n".join(message["content"] for message in messages)
                self.assertIn("【选区目标】要处理的选区正文。", combined)
                self.assertNotIn("【全文目标】当前文档的完整测试正文。", combined)
                self.assertIn("【补充要求】保持事实准确", combined)

    def test_document_scope_never_leaks_selection_as_target(self):
        for template_id in BUILTIN_TEMPLATES:
            with self.subTest(template=template_id):
                messages = self.manager.render(template_id, self.context, instruction="【补充要求】保持事实准确", scope="document")
                combined = "\n".join(message["content"] for message in messages)
                self.assertIn("【全文目标】当前文档的完整测试正文。", combined)
                self.assertNotIn("【选区目标】要处理的选区正文。", combined)
                self.assertIn("【补充要求】保持事实准确", combined)

    def test_proofread_uses_minimal_corrections_not_general_rewriting(self):
        template = self.manager.get("proofread")
        self.assertEqual(template.result_mode, "replace")
        self.assertIn("严格的中文文稿校对", template.prompt)
        self.assertIn("最小修改原则", template.prompt)
        self.assertIn("正确的句子尽量原样保留", template.prompt)
        self.assertIn("未发现需要修改的问题", template.prompt)
        self.assertIn("附近上下文，仅供核对", template.prompt)

    def test_expand_is_substantive_expansion_not_generic_polish(self):
        template = self.manager.get("expand")
        self.assertEqual(template.name, "扩写")
        self.assertIn("实质性扩写", template.prompt)
        self.assertIn("而不是仅做润色", template.prompt)
        self.assertIn("不得虚构事实", template.prompt)

    def test_every_rewrite_mode_receives_only_the_explicit_target(self):
        for mode in REWRITE_TASKS:
            with self.subTest(mode=mode):
                messages = build_rewrite_messages(self.context.selection, mode, context=self.context)
                combined = "\n".join(message["content"] for message in messages)
                self.assertIn(self.context.selection, combined)
                self.assertNotIn(self.context.document, combined)
                self.assertIn("只输出改写后的正文", combined)

    def test_expand_rewrite_mode_demands_visible_substantive_expansion(self):
        task = REWRITE_TASKS["expand"]
        self.assertEqual(task.label, "扩写")
        self.assertIn("实质扩展论述", task.instruction)
        self.assertIn("比原文更充实", task.quality_bar)

    def test_continue_remains_insert_only(self):
        template = self.manager.get("continue")
        self.assertEqual(template.result_mode, "insert")
        messages = self.manager.render("continue", self.context, scope="selection")
        prompt = messages[1]["content"]
        self.assertIn("只输出新增内容", prompt)
        self.assertIn("【选区目标】要处理的选区正文。", prompt)
        self.assertNotIn("【全文目标】当前文档的完整测试正文。", prompt)


if __name__ == "__main__":
    unittest.main()
