"""Prevent DOCX/HTML official-page settings from drifting."""
from pathlib import Path

from services.export.official_layout import LAYOUT, official_css_contract


def test_css_is_projected_from_word_layout():
    root = Path(__file__).resolve().parents[1]
    assert (root / 'css' / 'official_layout.generated.css').read_text(encoding='utf-8') == official_css_contract()
    assert LAYOUT['page_height_mm'] - LAYOUT['top_margin_mm'] - LAYOUT['bottom_margin_mm'] == 225
    assert LAYOUT['page_width_mm'] - LAYOUT['left_margin_mm'] - LAYOUT['right_margin_mm'] == 156


def test_preview_does_not_use_cost_pagination():
    src = (Path(__file__).resolve().parents[1] / 'js/plugins/official_document/preview.js').read_text(encoding='utf-8')
    assert 'blockCost(' not in src
    assert 'appendMeasuredPages(' in src


def test_no_second_copy_of_official_assets():
    root = Path(__file__).resolve().parents[1]
    from weavien.product_plugins.official_resources import official_template_path
    assert official_template_path().is_file()
    assert not (root / 'services/export/templates/official_standard.docx').exists()
    assert not (root / 'services/export/official_layout.json').exists()
