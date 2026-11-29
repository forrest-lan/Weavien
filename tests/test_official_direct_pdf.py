"""Direct PDF preview needs neither Windows nor Word."""
import base64
import unittest

from services.export.blocks import build_blocks
from services.export.official_pdf import render_official_pdf
from runtime.office import OfficeExportService


class DirectOfficialPdfTests(unittest.TestCase):
    def test_multpage_unicode_without_office(self):
        source = '# 一、工作要求\n\n' + '中文公文内容。' * 1500
        data = render_official_pdf(build_blocks(source))
        self.assertTrue(data.startswith(b'%PDF-'))
        from io import BytesIO
        self.assertGreater(len(data), 5000)

    def test_service_returns_encoded_pdf(self):
        instance = object.__new__(OfficeExportService)
        from weavien.product_plugins.official_document import build_official_document_plugin
        from services.export.official_title import official_blocks_from_source
        instance.set_official_document_type({'source_to_blocks': official_blocks_from_source})
        outcome = instance.render_official_preview('## 一、工作要求\n\n应加强管理。')
        self.assertTrue(outcome['ok'], outcome)
        self.assertTrue(base64.b64decode(outcome['pdfBase64']).startswith(b'%PDF-'))
