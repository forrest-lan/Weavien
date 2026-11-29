import tempfile
import unittest
from pathlib import Path

from runtime.files import FileSystemService


class WorkspaceFileOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.files = FileSystemService()

    def test_rename_supported_file_and_preserve_extension_when_omitted(self):
        source = self.root / "旧稿.md"
        source.write_text("正文", encoding="utf-8")
        result = self.files.rename_markdown_file(str(self.root), str(source), "新稿")
        self.assertTrue(result["ok"], result)
        target = self.root / "新稿.md"
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_text(encoding="utf-8"), "正文")
        self.assertFalse(source.exists())

    def test_rename_rejects_overwrite_and_unsupported_extension(self):
        source = self.root / "源.md"
        existing = self.root / "目标.md"
        source.write_text("源", encoding="utf-8")
        existing.write_text("目标", encoding="utf-8")
        self.assertFalse(self.files.rename_markdown_file(str(self.root), str(source), existing.name)["ok"])
        self.assertFalse(self.files.rename_markdown_file(str(self.root), str(source), "坏文件.exe")["ok"])
        self.assertTrue(source.exists())
        self.assertEqual(existing.read_text(encoding="utf-8"), "目标")

    def test_operations_cannot_escape_workspace(self):
        outside = self.root.parent / f"{self.root.name}-outside.md"
        outside.write_text("保留", encoding="utf-8")
        self.addCleanup(lambda: outside.exists() and outside.unlink())
        self.assertFalse(self.files.delete_markdown_file(str(self.root), str(outside))["ok"])
        self.assertFalse(self.files.rename_markdown_file(str(self.root), str(outside), "改名.md")["ok"])
        self.assertTrue(outside.exists())

    def test_delete_removes_only_requested_file(self):
        target = self.root / "删除.md"
        keep = self.root / "保留.txt"
        target.write_text("删", encoding="utf-8")
        keep.write_text("留", encoding="utf-8")
        result = self.files.delete_markdown_file(str(self.root), str(target))
        self.assertTrue(result["ok"], result)
        self.assertFalse(target.exists())
        self.assertTrue(keep.exists())


if __name__ == "__main__":
    unittest.main()
