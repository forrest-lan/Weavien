from pathlib import Path
import base64
import pytest
from services.export.image_embed import embed_local_images
from services.export.pdf import printable_html

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL/nwAAAABJRU5ErkJggg==')

def test_embed_relative_asset_in_html_and_pdf_source(tmp_path):
    source = tmp_path / 'article.md'
    source.write_text('![图片](assets/test.png)', encoding='utf-8')
    (tmp_path / 'assets').mkdir()
    (tmp_path / 'assets/test.png').write_bytes(PNG)
    page = printable_html(source.read_text(), title='Test')
    assert 'assets/test.png' in page
    standalone = embed_local_images(page, str(source))
    assert 'src="data:image/png;base64,' in standalone
    assert 'src="assets/test.png"' not in standalone
    assert 'text-indent: 2em' in standalone


def test_no_silent_missing_image(tmp_path):
    source = tmp_path / 'article.md'
    with pytest.raises(FileNotFoundError):
        embed_local_images('<img src="assets/missing.png">', str(source))


def test_does_not_fetch_remote(tmp_path):
    page = '<img src="https://example.org/a.png">'
    assert embed_local_images(page, str(tmp_path / 'a.md')) == page

class _SaveTo:
    def __init__(self, path): self.path = path
    def choose_save_path(self, *args, **kwargs): return str(self.path)

class _CapturingPrinter:
    def __init__(self): self.print_html = ''
    def available(self): return True
    def print_to_pdf(self, html_path, pdf_path):
        self.print_html = Path(html_path).read_text(encoding='utf-8')
        Path(pdf_path).write_bytes(b'%PDF-1.4\nTEST\n')
        return True


def test_actual_html_export_embeds_asset_from_markdown_directory(tmp_path):
    from runtime.office import OfficeExportService
    md = tmp_path / 'notes' / 'x.md'
    md.parent.mkdir()
    md.write_text('测试 ![图片](assets/a.png)', encoding='utf-8')
    (md.parent / 'assets').mkdir()
    (md.parent / 'assets' / 'a.png').write_bytes(PNG)
    output = tmp_path / 'other' / 'out.html'
    result = OfficeExportService(_SaveTo(output)).export_html(md.read_text(), 'out.html', 'light', str(md))
    assert result['ok'], result
    page = output.read_text(encoding='utf-8')
    assert 'src="data:image/png;base64,' in page
    assert 'src="assets/a.png"' not in page


def test_actual_pdf_export_passes_embedded_html_to_printer(tmp_path):
    from runtime.office import OfficeExportService
    md = tmp_path / 'notes' / 'x.md'
    md.parent.mkdir()
    md.write_text('![图片](assets/a.png)', encoding='utf-8')
    (md.parent / 'assets').mkdir()
    (md.parent / 'assets' / 'a.png').write_bytes(PNG)
    printer = _CapturingPrinter()
    service = OfficeExportService(_SaveTo(tmp_path / 'out.pdf'))
    service.set_printer(printer)
    result = service.export_pdf(md.read_text(), 'out.pdf', 'light', str(md))
    assert result['ok'], result
    assert 'src="data:image/png;base64,' in printer.print_html


def test_missing_local_image_is_visible_export_error(tmp_path):
    from runtime.office import OfficeExportService
    source = tmp_path / 'doc.md'
    source.write_text('![图片](assets/gone.png)', encoding='utf-8')
    result = OfficeExportService(_SaveTo(tmp_path / 'out.html')).export_html(source.read_text(), 'out.html', 'light', str(source))
    assert not result['ok'] and '图片不存在' in result['error']


def test_builtin_public_image_in_html_and_pdf(tmp_path):
    from runtime.office import OfficeExportService
    from services.export.image_embed import embed_local_images
    example = '<img src="/public/weavien-image-demo.svg">'
    embedded = embed_local_images(example, None)
    assert 'src="data:image/svg+xml;base64,' in embedded
    html_path = tmp_path / 'example.html'
    result = OfficeExportService(_SaveTo(html_path)).export_html('![示例图片](/public/weavien-image-demo.svg)', 'example.html')
    assert result['ok'], result
    assert 'data:image/svg+xml;base64,' in html_path.read_text(encoding='utf-8')
    printer = _CapturingPrinter()
    service = OfficeExportService(_SaveTo(tmp_path / 'example.pdf'))
    service.set_printer(printer)
    result = service.export_pdf('![示例图片](/public/weavien-image-demo.svg)', 'example.pdf')
    assert result['ok'], result
    assert 'data:image/svg+xml;base64,' in printer.print_html

def test_existing_data_uri_survives():
    uri = 'data:image/png;base64,' + base64.b64encode(PNG).decode('ascii')
    assert embed_local_images(f'<img src="{uri}">', None) == f'<img src="{uri}">'
