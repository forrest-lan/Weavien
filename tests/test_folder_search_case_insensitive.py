import threading
from runtime.search import search_files


def test_search_case_insensitive_and_actual_match(tmp_path):
    (tmp_path / "notes.md").write_text("AI\nai\nAi\n人工智能\n", encoding="utf-8")
    found = list(search_files(tmp_path, "ai", threading.Event()))
    assert [r["match"] for r in found] == ["AI", "ai", "Ai"]
    assert [r["line"] for r in found] == [1, 2, 3]


def test_search_unicode_case_and_column(tmp_path):
    (tmp_path / "a.md").write_text("😀AbC", encoding="utf-8")
    found = list(search_files(tmp_path, "abc", threading.Event()))
    assert found[0]["column"] == 3
    assert found[0]["match"] == "AbC"
