"""Preview must choose actual DOCX layout when available and clearly mark fallback."""
import base64
import unittest
from unittest.mock import patch

from runtime.office import OfficeExportService
from services.export.official_title import official_blocks_from_source


class OfficialWordPreviewTests(unittest.TestCase):
    def setUp(self):
        self.service = object.__new__(OfficeExportService)
        self.service.set_official_document_type({'source_to_blocks': official_blocks_from_source})

    def test_word_engine_preferred(self):
        with patch('services.export.official_word_pdf.render_official_word_pdf', return_value=b'%PDF-Word'):
            with patch('services.export.official_pdf.render_official_pdf', side_effect=AssertionError('fallback invoked')):
                result = self.service.render_official_preview('第一条非空为标题\n正文')
        self.assertTrue(result['ok'])
        self.assertEqual(result['engine'], 'word')
        self.assertEqual(base64.b64decode(result['pdfBase64']), b'%PDF-Word')

    def test_portable_fallback_explicit(self):
        with patch('services.export.official_word_pdf.render_official_word_pdf', return_value=None):
            result = self.service.render_official_preview('第一条非空为标题\n正文')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['engine'], 'portable')
        self.assertTrue(base64.b64decode(result['pdfBase64']).startswith(b'%PDF-'))
