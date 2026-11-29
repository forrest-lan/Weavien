from pathlib import Path
from zipfile import ZipFile
from services.export.docx import render_docx
from weavien.product_plugins.official_resources.title import official_blocks_from_source
from runtime.office import OfficeExportService


def test_official_docx_contains_image(tmp_path):
    blocks = official_blocks_from_source('工作报告\n\n正文 ![图注](/public/weavien-image-demo.svg)\n')
    target = tmp_path / 'report.docx'
    render_docx(blocks, target, style='official')
    with ZipFile(target) as doc:
        assert any(n.startswith('word/media/image') for n in doc.namelist())


def test_docx_dialog_uses_source_md_filename():
    class Capture:
        name = None
        def choose_save_path(self, name, *args):
            self.name = name
            return None
    dialog = Capture()
    OfficeExportService(dialog).export_docx('word', 'Untitled.docx', source_path='C:/notes/中文报告.md')
    assert dialog.name == '中文报告.docx'
