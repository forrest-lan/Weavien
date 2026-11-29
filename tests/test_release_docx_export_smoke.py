from pathlib import Path
from zipfile import ZipFile

from runtime.office import OfficeExportService


class SaveDialog:
    def __init__(self, path):
        self.path = path

    def choose_save_path(self, *_args, **_kwargs):
        return str(self.path)


def test_official_docx_export_creates_valid_word_package(tmp_path):
    target = tmp_path / '公文验收.docx'
    service = OfficeExportService(SaveDialog(target))
    from services.export.official_title import official_blocks_from_source
    service.set_official_document_type({'source_to_blocks': official_blocks_from_source})
    result = service.export_docx('# 关于工作的通知\n\n各单位：\n\n## 一、落实要求\n\n　　请认真落实。', target.name, 'official', '')
    assert result['ok'] is True
    assert target.is_file()
    with ZipFile(target) as archive:
        assert archive.testzip() is None
        assert 'word/document.xml' in archive.namelist()
        body = archive.read('word/document.xml').decode('utf-8')
        assert '落实要求' in body


def test_export_menu_errors_are_visible():
    script = (Path(__file__).resolve().parents[1] / 'js/main.js').read_text(encoding='utf-8')
    assert 'globalThis.alert?.(message)' in script
    assert 'Promise.resolve().then(() => run.apply(exports, args))' in script
