import tempfile
import unittest
from pathlib import Path
from runtime.host import HostRuntime
from runtime.files import FileSystemService

class WorkspaceRecursiveListingTests(unittest.TestCase):
    def test_recursive_workspace_only_and_nested_rename(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp); app = base/'app'; app.mkdir()
            root = base/'notes'; root.mkdir()
            sub = root/'project'/'drafts'; sub.mkdir(parents=True)
            (root/'top.md').write_text('# Top', encoding='utf8')
            child = sub/'note.md'; child.write_text('# Nested', encoding='utf8')
            (sub/'ignore.py').write_text('pass', encoding='utf8')
            f = FileSystemService()
            self.assertEqual(len(f.list_markdown_files(str(root))), 1)
            host = HostRuntime(app)
            host.set_workspace_directory(str(root))
            files = host.workspace_snapshot()['files']
            self.assertEqual({x['relativePath'] for x in files}, {'top.md', 'project/drafts/note.md'})
            result = f.rename_markdown_file(str(root), str(child), 'renamed')
            self.assertTrue(result['ok'], result)
            self.assertTrue((sub/'renamed.md').exists())
            self.assertFalse((root/'renamed.md').exists())
            self.assertTrue(f.delete_markdown_file(str(root), str(sub/'renamed.md'))['ok'])

if __name__ == '__main__': unittest.main()
