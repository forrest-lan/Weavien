"""Knowledge background job reports incomplete indexing honestly."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from services.knowledge import RagService


class RagIndexJobStatusTests(unittest.TestCase):
    def test_partial_file_failure_is_not_reported_as_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'sources'
            folder.mkdir()
            good = folder / 'good.md'
            bad = folder / 'bad.md'
            good.write_text('# Working\n\nSearchable content.', encoding='utf-8')
            bad.write_text('# Failing\n\nOther text.', encoding='utf-8')
            service = RagService(root / 'knowledge.db', root / 'notes.db')
            original = service.knowledge.import_file

            def import_file(path):
                if Path(path).name == 'bad.md':
                    raise OSError('simulated read failure')
                return original(path)

            try:
                with patch.object(service.knowledge, 'import_file', side_effect=import_file):
                    job_id = service.start_folder_index(folder)['jobId']
                    for _ in range(200):
                        status = service.job_status(job_id)
                        if status['state'] not in ('queued', 'running'):
                            break
                        time.sleep(0.01)
                self.assertEqual(status['state'], 'completed_with_errors', status)
                self.assertFalse(status['result']['ok'])
                self.assertEqual(len(status['result']['errors']), 1)
                self.assertTrue(service.search_knowledge('Searchable')['citations'])
                self.assertTrue(good.exists())
                self.assertTrue(bad.exists())
            finally:
                service.close()


if __name__ == '__main__':
    unittest.main()
