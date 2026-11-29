from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch

from runtime.office import OfficeExportService
from services.export.image_embed import svg_png_for_word

class SaveDialog:
    def __init__(self, path): self.path = path
    def choose_save_path(self, *args, **kwargs): return str(self.path)

def test_packaged_example_without_cairosvg():
    import importlib
    original = importlib.import_module
    def refuse(name, *args, **kwargs):
        if name == 'cairosvg': raise ImportError('pretend absent')
        return original(name, *args, **kwargs)
    with patch('importlib.import_module', side_effect=refuse):
        output = svg_png_for_word(b'<svg/>', '/public/weavien-image-demo.svg')
    assert output.startswith(b'\x89PNG')

def test_official_word_export_without_cairosvg(tmp_path):
    import importlib
    original = importlib.import_module
    def refuse(name, *args, **kwargs):
        if name == 'cairosvg': raise ImportError('pretend absent')
        return original(name, *args, **kwargs)
    from services.export.official_title import official_blocks_from_source
    svc = OfficeExportService(SaveDialog(tmp_path/'sample.docx'))
    svc.set_official_document_type({'source_to_blocks':official_blocks_from_source})
    with patch('importlib.import_module', side_effect=refuse):
        result = svc.export_docx('# Example\n\n![Demo](/public/weavien-image-demo.svg)', 'sample.docx','official','')
    assert result['ok'], result
    with ZipFile(tmp_path/'sample.docx') as z:
        assert any(x.startswith('word/media/') and x.endswith('.png') for x in z.namelist())
