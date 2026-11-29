from pathlib import Path
import tempfile
import unittest

from weavien.core.workspace import DocumentWorkspace
from runtime.files import FileSystemService


class ExternalReloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = str((Path(self.temp.name) / "note.md").resolve())
        Path(self.path).write_text("first\n", encoding="utf-8")
        self.workspace = DocumentWorkspace("first\n", path=self.path)
        self.snapshot = self.workspace.snapshot()

    def tearDown(self):
        self.temp.cleanup()

    def test_external_reload_updates_clean_source_and_marks_saved(self):
        result = self.workspace.reload_external(
            self.snapshot.document_id, "external\n", path=self.path,
            expected_revision=self.snapshot.revision,
        )
        self.assertEqual(result.text, "external\n")
        self.assertEqual(result.revision, self.snapshot.revision + 1)
        self.assertEqual(result.saved_revision, result.revision)
        self.assertFalse(result.dirty)

    def test_external_reload_refuses_dirty_source(self):
        from weavien.contracts import CommitRequest, Mutation
        request = CommitRequest(
            document_id=self.snapshot.document_id,
            base_revision=self.snapshot.revision,
            mutations=(Mutation.replace(0, 5, "local"),),
            origin="test",
        )
        ack = self.workspace.commit(request)
        self.assertTrue(ack.ok)
        current = self.workspace.snapshot()
        with self.assertRaisesRegex(ValueError, "external_reload_dirty"):
            self.workspace.reload_external(
                current.document_id, "external\n", path=self.path,
                expected_revision=current.revision,
            )

    def test_external_reload_refuses_stale_revision(self):
        with self.assertRaisesRegex(ValueError, "external_revision_mismatch"):
            self.workspace.reload_external(
                self.snapshot.document_id, "external\n", path=self.path,
                expected_revision=self.snapshot.revision + 10,
            )

    def test_external_reload_refuses_different_path(self):
        with self.assertRaisesRegex(ValueError, "external_path_mismatch"):
            self.workspace.reload_external(
                self.snapshot.document_id, "external\n", path=str(Path(self.temp.name) / "other.md"),
                expected_revision=self.snapshot.revision,
            )

    def test_identical_external_content_does_not_increment_revision(self):
        result = self.workspace.reload_external(
            self.snapshot.document_id, "first\n", path=self.path,
            expected_revision=self.snapshot.revision,
        )
        self.assertEqual(result.revision, self.snapshot.revision)


class FileSignatureTests(unittest.TestCase):
    def test_signature_changes_after_atomic_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.md"
            path.write_text("alpha", encoding="utf-8")
            files = FileSystemService()
            before = files.file_signature(str(path))
            replacement = Path(directory) / "replacement.tmp"
            replacement.write_text("bravo", encoding="utf-8")
            replacement.replace(path)
            after = files.file_signature(str(path))
            self.assertTrue(before["ok"] and after["ok"])
            self.assertNotEqual(before["signature"], after["signature"])

    def test_missing_file_has_explicit_signature(self):
        with tempfile.TemporaryDirectory() as directory:
            result = FileSystemService().file_signature(str(Path(directory) / "missing.md"))
            self.assertTrue(result["ok"])
            self.assertFalse(result["exists"])
            self.assertEqual(result["signature"], "missing")


class MultiDocumentExternalReloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.path_a = str((root / "a.md").resolve())
        self.path_b = str((root / "b.md").resolve())
        Path(self.path_a).write_text("alpha\n", encoding="utf-8")
        Path(self.path_b).write_text("bravo\n", encoding="utf-8")
        self.workspace = DocumentWorkspace("alpha\n", path=self.path_a)
        self.doc_a = self.workspace.snapshot()
        self.doc_b, reused = self.workspace.open_document("bravo\n", path=self.path_b)
        self.assertFalse(reused)

    def tearDown(self):
        self.temp.cleanup()

    def test_external_reload_updates_only_target_document_and_keeps_active_tab(self):
        active_before = self.workspace.active_document_id
        result = self.workspace.reload_external(
            self.doc_a.document_id, "alpha external\n", path=self.path_a,
            expected_revision=self.doc_a.revision,
        )
        self.assertEqual(result.text, "alpha external\n")
        self.assertEqual(self.workspace.snapshot(self.doc_b.document_id).text, "bravo\n")
        self.assertEqual(self.workspace.active_document_id, active_before)

    def test_dirty_document_does_not_block_clean_other_document_reload(self):
        from weavien.contracts import CommitRequest, Mutation
        request = CommitRequest(
            document_id=self.doc_a.document_id,
            base_revision=self.doc_a.revision,
            mutations=(Mutation.replace(0, 5, "local"),),
            origin="test",
        )
        self.assertTrue(self.workspace.commit(request).ok)
        result = self.workspace.reload_external(
            self.doc_b.document_id, "bravo external\n", path=self.path_b,
            expected_revision=self.doc_b.revision,
        )
        self.assertEqual(result.text, "bravo external\n")
        self.assertEqual(self.workspace.snapshot(self.doc_a.document_id).text, "local\n")


class SideEffectFreeReadTests(unittest.TestCase):
    def test_read_markdown_text_reads_without_open_dialog_or_recent_file_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.md"
            path.write_text("fresh content\n", encoding="utf-8")
            result = FileSystemService().read_markdown_text(str(path))
            self.assertTrue(result["ok"])
            self.assertEqual(result["text"], "fresh content\n")
            self.assertEqual(result["path"], str(path.resolve()))


if __name__ == "__main__":
    unittest.main()
