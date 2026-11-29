"""Regression guard: only the addressee line is flush-left in HTML preview."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_recipient_class_is_applied_before_pagination():
    js = (ROOT / "js/plugins/official_document/preview.js").read_text(encoding="utf-8")
    css = (ROOT / "css/official_preview_page.css").read_text(encoding="utf-8")
    assert "following.isOfficialRecipient = true" in js
    assert 'if (block.isOfficialRecipient) el.classList.add("official-recipient")' in js
    assert ".official-recipient { text-indent:0; }" in css
    assert "const { pageCount, oversized } = appendMeasuredPages(blocks, revision)" in js
