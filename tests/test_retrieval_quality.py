import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from services.knowledge.retrieval_quality import rerank
from services.knowledge.rag_service import RagService


class RetrievalQualityTests(unittest.TestCase):
    def test_no_model_uses_lexical_without_fake_scores(self):
        rows = [{'content': '电磁辐射的定义'}]
        with patch.dict('os.environ', {'WEAVIEN_RERANKER_PATH': ''}):
            result, method = rerank('电磁辐射', rows)
        self.assertEqual(method, 'lexical')
        self.assertEqual(result, rows)
        self.assertNotIn('rerankScore', result[0])

    def test_missing_model_is_safe(self):
        result, method = rerank('问题', [{'content': '答案'}], model_path='/no/such/local/model')
        self.assertEqual(method, 'lexical_model_unavailable')
        self.assertEqual(len(result), 1)

    def test_service_reports_retrieval_method_and_sources(self):
        with tempfile.TemporaryDirectory() as d:
            service = RagService(Path(d) / 'knowledge.sqlite3', Path(d) / 'notes.sqlite3')
            try:
                service.knowledge.import_text('物理', '# 电磁辐射\n\n电磁辐射是变化的电磁场向外传播能量的现象。')
                with patch.dict('os.environ', {'WEAVIEN_RERANKER_PATH': ''}):
                    result = service.search_knowledge('电磁辐射')
                self.assertEqual(result['retrievalMethod'], 'lexical')
                self.assertTrue(result['citations'])
                self.assertEqual(result['citations'][0]['sourceKind'], 'knowledge')
            finally:
                service.close()
