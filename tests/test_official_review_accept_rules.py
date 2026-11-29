from services.official.checker import check_document


def _apply_one(source, code):
    item = next(i for i in check_document(source)['issues'] if i['code'] == code)
    fix = item['fix']
    return source[:fix['from']] + fix['replacement'] + source[fix['to']:]


def test_accept_space_before_punctuation_changes_source():
    assert _apply_one('正文 ，结束', 'space-before-punctuation') == '正文，结束'


def test_accept_trailing_space_changes_source():
    assert _apply_one('正文   \n结束', 'trailing-space') == '正文\n结束'


def test_accept_redundant_blank_lines_preserves_single_blank():
    text = '第一段\n\n\n\n第二段'
    assert _apply_one(text, 'redundant-blank-lines') == '第一段\n\n第二段'


def test_blank_lines_inside_fenced_code_are_not_touched():
    text = '```md\n\n\n\ncode\n```\n'
    assert not any(i['code'] == 'redundant-blank-lines' for i in check_document(text)['issues'])


def test_windows_line_ending_redundant_blank_lines():
    text = '一\r\n\r\n\r\n二'
    assert _apply_one(text, 'redundant-blank-lines') == '一\r\n\r\n二'
