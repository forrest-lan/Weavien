from pathlib import Path
from docx import Document
from services.export.blocks import build_blocks
from services.export.docx import render_docx


def test_official_template_styles_and_mapping(tmp_path):
    target = tmp_path / 'official.docx'
    source = '# 关于做好有关工作的通知\n\n各单位：\n\n一、加强组织领导\n\n（一）明确工作责任\n\n1. 做好检查\n\n（1）落实措施\n\n正文应保持仿宋格式。'
    render_docx(build_blocks(source), target, style='official')
    doc = Document(target)
    names = [(p.text, p.style.name) for p in doc.paragraphs if p.text.strip()]
    assert any('Weavien Official Title' == s for t,s in names if '关于做好' in t), names
    for label, style in [('一、','Weavien Official Level 1'),('（一）','Weavien Official Level 2'),('1.','Weavien Official Level 3'),('（1）','Weavien Official Level 4')]:
        assert any(t.startswith(label) and s == style for t,s in names), names
    assert all(not s.startswith('Heading') and not s.startswith('List ') for _,s in names)
    assert doc.sections[0].page_width.mm > 209


def test_comfortable_docx_keeps_original_styles(tmp_path):
    target = tmp_path / 'normal.docx'
    render_docx(build_blocks('# 标题\n\n正常正文'), target, style='comfortable')
    doc = Document(target)
    assert any(p.style.name == 'Heading 1' for p in doc.paragraphs)


def test_attachment_continuation_and_signature_are_not_headings(tmp_path):
    source = ('# 关于有关事项的通知\n\n一、做好工作\n\n附件：1. 第一项任务清单\n\n'
              '2. 第二项任务清单\n\n某某市生态环境局\n\n2026 年 10 月 16 日')
    path = tmp_path / 'attachment.docx'
    render_docx(build_blocks(source), path, style='official')
    doc = Document(path)
    rows = [(p.text.strip(), p.style.name) for p in doc.paragraphs if p.text.strip()]
    assert any(t.startswith('附件：') and s == 'Weavien Official Attachment' for t,s in rows), rows
    assert any('第二项' in t and s == 'Weavien Official Attachment' for t,s in rows), rows
    assert any(t == '某某市生态环境局' and s == 'Weavien Official Signature' for t,s in rows), rows
    assert any('2026' in t and s == 'Weavien Official Date' for t,s in rows), rows
    assert doc.styles['Weavien Official Body'].paragraph_format.widow_control is True
