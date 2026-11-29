"""2.4.1 regression: compound topics must not be reported as no-match.

A user topic often concatenates two concepts (知识库检索 = 知识库 + 检索) while a
source mentions them in separate sentences. FTS candidates may exist but the
old relevance filter required a contiguous three-character fragment and
discarded every candidate, so OFES always failed with knowledge_no_match.
"""
from __future__ import annotations

from pathlib import Path

from services.knowledge import RagBridge, RagService
from services.knowledge.local_knowledge import LocalKnowledgeService


def _service(tmp_path: Path) -> LocalKnowledgeService:
    return LocalKnowledgeService(tmp_path / "notes.sqlite3", source_kind="note")


def test_concepts_written_separately_still_match(tmp_path):
    service = _service(tmp_path)
    note = tmp_path / "knowledge.md"
    text = ("# 资料管理\n\n本项目的知识库用于长期资料管理。\n\n"
            "## 使用方式\n\n检索功能支持按标题与正文查找，并返回来源路径。\n")
    note.write_text(text, encoding="utf-8")
    service.index_note_file(str(note), "资料管理", text)

    result = service.search("知识库检索", limit=5)
    assert result["results"], "compound topic must match separately written concepts"
    assert "知识库" in result["results"][0]["content"] or "检索" in result["results"][0]["content"]


def test_single_concept_queries_keep_working(tmp_path):
    service = _service(tmp_path)
    note = tmp_path / "risk.md"
    text = "# 风险\n\n项目风险需要提前识别，并安排缓解措施。\n"
    note.write_text(text, encoding="utf-8")
    service.index_note_file(str(note), "风险", text)
    assert service.search("风险")["results"]
    assert service.search("项目风险")["results"]


def test_unrelated_queries_still_return_no_match(tmp_path):
    service = _service(tmp_path)
    note = tmp_path / "project.md"
    text = "# 项目\n\n本项目记录资源管理与计划安排。\n"
    note.write_text(text, encoding="utf-8")
    service.index_note_file(str(note), "项目", text)
    for query in ("火星殖民计划", "股票市场行情", "烘焙蛋糕配方", "zzzz", "1234567890"):
        assert service.search(query)["results"] == [], query


def test_single_character_or_empty_query_is_ignored(tmp_path):
    service = _service(tmp_path)
    note = tmp_path / "any.md"
    note.write_text("# 任何\n\n这里有大量内容。\n", encoding="utf-8")
    service.index_note_file(str(note), "任何", note.read_text(encoding="utf-8"))
    assert service.search("的")["results"] == []
    assert service.search(" ")["results"] == []


def test_exact_phrase_outranks_scattered_concepts(tmp_path):
    service = _service(tmp_path)
    exact = tmp_path / "exact.md"
    exact_text = "# 资源租约\n\n资源租约在关系解除时必须全部释放。\n"
    exact.write_text(exact_text, encoding="utf-8")
    scattered = tmp_path / "scattered.md"
    scattered_text = "# 其他\n\n资源需要登记。租约到期后要复核。\n"
    scattered.write_text(scattered_text, encoding="utf-8")
    service.index_note_file(str(exact), "资源租约", exact_text)
    service.index_note_file(str(scattered), "其他", scattered_text)

    results = service.search("资源租约", limit=5)["results"]
    assert results
    assert results[0]["title"] == "资源租约"


def test_rag_service_citations_for_compound_topic(tmp_path):
    rag = RagService(tmp_path / "knowledge.sqlite3", tmp_path / "notes.sqlite3")
    try:
        rag.knowledge.import_text(
            "生命周期",
            "# 生命周期\n\n知识库负责资料来源管理。检索会返回 citation 标识。\n",
        )
        bridge = RagBridge()
        bridge.bind(rag)
        diagnostic = bridge.retrieve_diagnostic("mixed", "知识库检索")
        assert diagnostic["code"] == "ready"
        citations = diagnostic["citations"]
        assert citations and citations[0]["citationId"]
        assert citations[0]["snippet"]
    finally:
        rag.close()


def test_compound_query_requires_each_independent_concept(tmp_path):
    service = _service(tmp_path)
    only_knowledge = tmp_path / "only-knowledge.md"
    only_knowledge_text = "# 知识库\n\n知识库负责长期资料管理。\n"
    only_knowledge.write_text(only_knowledge_text, encoding="utf-8")
    both = tmp_path / "both.md"
    both_text = "# 组合主题\n\n知识库负责资料管理。\n\n检索负责定位资料。\n"
    both.write_text(both_text, encoding="utf-8")
    service.index_note_file(str(only_knowledge), "知识库", only_knowledge_text)
    service.index_note_file(str(both), "组合主题", both_text)

    results = service.search("知识库检索", limit=10)["results"]
    assert results
    assert {row["title"] for row in results} == {"组合主题"}
    assert any("知识库" in row["content"] for row in results)
    assert any("检索" in row["content"] for row in results)



def test_natural_what_is_query_does_not_require_question_phrase_in_source(tmp_path):
    service = _service(tmp_path)
    note = tmp_path / "weavien.md"
    text = (
        "# Weavien 项目介绍\\n\\n"
        "Weavien 是一个 Markdown-first 个人工作台，整合资料管理、本地 AI 和智能辅助。\\n"
        "它采用 OFES 开放功能单元系统，强调自治、可组合与可追溯。\\n"
    )
    note.write_text(text, encoding="utf-8")
    service.index_note_file(str(note), "Weavien 项目介绍", text)

    results = service.search("weavien是什么", limit=5)["results"]
    assert results, "question-intent words must not be treated as required evidence"
    assert any("Weavien" in row["content"] for row in results)


def test_what_is_query_works_through_mixed_rag_and_citations(tmp_path):
    rag = RagService(tmp_path / "knowledge.sqlite3", tmp_path / "notes.sqlite3")
    try:
        note = tmp_path / "weavien.md"
        text = "# Weavien\\n\\nWeavien 是一个 Markdown-first 个人工作台，整合本地 AI 与资料管理。\\n"
        note.write_text(text, encoding="utf-8")
        rag.notes.index_note_file(str(note), "Weavien", text)
        bridge = RagBridge()
        bridge.bind(rag)
        diagnostic = bridge.retrieve_diagnostic("mixed", "weavien是什么")
        assert diagnostic["code"] == "ready"
        assert diagnostic["citations"]
        assert diagnostic["citations"][0]["sourceKind"] == "note"
        assert diagnostic["citations"][0]["path"] == str(note)
    finally:
        rag.close()
