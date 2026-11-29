import tempfile
import unittest
from pathlib import Path
from runtime.host import HostRuntime
from runtime.bridge import RuntimeBridge

class MixedWorkspaceTests(unittest.TestCase):
    def test_workspace_recurses_and_marks_office_as_import_only(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); docs=root/'docs'; inner=docs/'nested'; inner.mkdir(parents=True)
            (docs/'note.md').write_text('# Note', encoding='utf8')
            (inner/'paper.docx').write_bytes(b'not actual docx')
            (inner/'read.pdf').write_bytes(b'not actual pdf')
            host=HostRuntime(root/'app')
            host.set_workspace_directory(str(docs))
            items={x['relativePath']:x for x in host.workspace_snapshot()['files']}
            self.assertEqual(set(items),{'note.md','nested/paper.docx','nested/read.pdf'})
            self.assertTrue(items['nested/paper.docx']['importOnly'])
            self.assertTrue(items['nested/read.pdf']['importOnly'])
            self.assertFalse(items['note.md'].get('importOnly',False))
            self.assertTrue(host.files.rename_markdown_file(str(docs),str(inner/'paper.docx'),"paper-renamed")["ok"])
            self.assertTrue((inner/"paper-renamed.docx").exists())
            self.assertFalse(host.files.rename_markdown_file(str(docs),str(inner/"paper-renamed.docx"),"bad.pdf")["ok"])
            self.assertTrue(host.files.delete_markdown_file(str(docs),str(inner/"paper-renamed.docx"))["ok"])
            self.assertFalse((inner/"paper-renamed.docx").exists())
            self.assertTrue(host.files.delete_markdown_file(str(docs),str(inner/"read.pdf"))["ok"])

    def test_workspace_current_document_folder_requires_existing_file(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); docs=root/'docs'; docs.mkdir()
            file=docs/'test.md';file.write_text('a',encoding='utf8')
            host=HostRuntime(root/'app')
            bridge=RuntimeBridge(host)
            result=bridge.use_document_folder_as_workspace(str(file))
            self.assertTrue(result["ok"],result)
            self.assertEqual(result["workspaceDirectory"],str(docs))
            invalid=bridge.use_document_folder_as_workspace(str(docs/"missing.md"))
            self.assertFalse(invalid["ok"])
            self.assertEqual(Path(host.workspace_directory()),docs)
            self.assertTrue(file.is_file())

if __name__=='__main__': unittest.main()
