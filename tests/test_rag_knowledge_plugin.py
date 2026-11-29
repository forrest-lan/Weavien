import tempfile
import unittest
from pathlib import Path
from services.knowledge import LocalKnowledgeService

class LocalKnowledgeServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = LocalKnowledgeService(self.root / "knowledge.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_search_and_source_traceability(self):
        article = self.root / "环境治理.md"
        article.write_text("# 环境治理\n\n加强工业企业污染治理，提升空气质量。\n\n## 工作机制\n\n强化部门协同与责任落实。", encoding="utf-8")
        result = self.db.import_file(article)
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["chunks"], 2)
        found = self.db.search("工业企业 污染治理")
        self.assertTrue(found["results"])
        self.assertEqual(found["results"][0]["path"], str(article.resolve()))

    def test_reimport_unchanged_and_update(self):
        article = self.root / "note.txt"
        article.write_text("第一版内容。", encoding="utf-8")
        self.assertFalse(self.db.import_file(article)["unchanged"])
        self.assertTrue(self.db.import_file(article)["unchanged"])
        article.write_text("第二版新内容。", encoding="utf-8")
        self.assertFalse(self.db.import_file(article)["unchanged"])
        self.assertTrue(self.db.search("第二版")["results"])

    def test_remove_source_never_deletes_original_file(self):
        article = self.root / "my.md"
        article.write_text("作者自己的文章内容。", encoding="utf-8")
        source_id = self.db.import_file(article)["sourceId"]
        result = self.db.remove_source(source_id)
        self.assertTrue(result["ok"])
        self.assertTrue(article.exists())
        self.assertFalse(self.db.list_sources()["sources"])

    def test_fragment_organizer_is_suggestion_only(self):
        a = self.root / "a.md"
        b = self.root / "b.md"
        a.write_text("# 环境治理\n\n加强工业企业污染治理，改善空气质量。", encoding="utf-8")
        b.write_text("# 污染治理工作\n\n工业企业应加强污染治理，改善空气质量。", encoding="utf-8")
        self.db.import_file(a); self.db.import_file(b)
        result = self.db.organize_fragments()
        self.assertTrue(result["ok"])
        self.assertEqual(result["method"], "lexical-overlap-suggestions")
        self.assertTrue(a.exists() and b.exists())

if __name__ == "__main__":
    unittest.main()
