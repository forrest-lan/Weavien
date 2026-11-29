"""AI template targets must remain scoped to the user's selection."""
import unittest

from services.ai.context import AIContext
from services.ai.templates import PromptTemplateManager
from services.ai.prompts import REWRITE_SYSTEM_PROMPT


class SelectionTemplateContracts(unittest.TestCase):
    def setUp(self):
        self.manager = PromptTemplateManager()
        self.context = AIContext(
            selection="要处理的选区，重复、重复。",
            nearby="不应改写的邻近段落。",
            document="不应改写的全文。",
        )

    def test_concise_receives_only_selection_and_shortening_rule(self):
        messages = self.manager.render("concise", self.context, scope="selection")
        combined = "\n".join(item["content"] for item in messages)
        self.assertIn(self.context.selection, combined)
        self.assertNotIn(self.context.nearby, combined)
        self.assertNotIn(self.context.document, combined)
        self.assertIn("明显短于原文", combined)
        self.assertNotIn("输出长度应与目标文本相当", combined)

    def test_continuation_uses_selection_without_neighbor_document(self):
        messages = self.manager.render("continue", self.context, scope="selection")
        prompt = messages[1]["content"]
        self.assertIn(self.context.selection, prompt)
        self.assertNotIn(self.context.nearby, prompt)
        self.assertNotIn(self.context.document, prompt)
        self.assertIn("只输出新增内容", prompt)

    def test_continue_with_explicit_full_document(self):
        messages = self.manager.render("continue", self.context, scope="document")
        prompt = messages[1]["content"]
        self.assertIn(self.context.document, prompt)
        self.assertNotIn(self.context.selection, prompt)

    def test_rewrite_system_leaves_length_to_task(self):
        self.assertIn("精简应明显缩短", REWRITE_SYSTEM_PROMPT)
        self.assertNotIn("输出长度应与目标文本相当", REWRITE_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
