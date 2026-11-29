"""Local knowledge index for external sources and the note workspace.

The service stores both domains in separate SQLite files supplied by the
composition root. ``source_kind`` remains part of every row so a future store
can share infrastructure without losing the note/reference boundary.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

from services.markdown_standardization import MarkdownStandardizationService

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt"}
SOURCE_KINDS = frozenset({"reference", "note"})
_INDEX_VERSION = 3
_CHUNKER_VERSION = "markdown:2"
_PARSER_PLAIN = "plain:1"
_PARSER_NOTE = "note:1"
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_WORD = re.compile(r"[A-Za-z0-9_]{2,}|[\u3400-\u9fff]{2,}")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _terms(text: str) -> set[str]:
    terms = {t.lower() for t in _WORD.findall(text)}
    # Chinese text is also indexed as overlapping bigrams, avoiding a dependency
    # on a heavyweight tokenizer for the low-resource first milestone.
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        terms.update(run[i:i + 2] for i in range(max(0, len(run) - 1)))
    return terms


def _query_terms(query: str) -> list[str]:
    terms: list[str] = []
    for token in re.findall(r"[A-Za-z0-9_]{2,}", str(query or "")):
        value = token.casefold()
        if value not in terms:
            terms.append(value)
    for run in re.findall(r"[\u3400-\u9fff]+", str(query or "")):
        if len(run) >= 2 and run not in terms:
            terms.append(run)
        for index in range(max(0, len(run) - 1)):
            bigram = run[index:index + 2]
            if bigram not in terms:
                terms.append(bigram)
    return terms


def _positive_position(text: str, phrase: str) -> int:
    value = str(text or "").casefold()
    target = str(phrase or "").casefold()
    if not target:
        return -1
    start = 0
    while True:
        index = value.find(target, start)
        if index < 0:
            return -1
        prefix = value[max(0, index - 2):index]
        if not any(marker in prefix for marker in ("非", "不", "无", "未", "禁")):
            return index
        start = index + 1


# Small, transparent CJK lexicon for compound-topic segmentation. It is not
# intended to replace a full tokenizer; unknown runs remain one concept rather
# than being split into overlapping bigrams that inflate coverage.
_CJK_STOPWORDS = frozenset({
    "的", "了", "时", "中", "与", "及", "并", "和", "在", "对", "按",
    # Query-intent phrases are not evidence concepts. Requiring their literal
    # appearance causes natural questions such as “Weavien 是什么” to fail.
    "如何", "是否", "是什么", "什么是", "是啥", "啥是", "为什么", "怎么",
    "怎么样", "有哪些", "有哪一些", "谁是", "是谁", "能否", "可否",
    "介绍一下", "说明一下", "请问", "吗", "呢",
})

_CJK_CONCEPTS = frozenset({
    "知识库", "知识管理", "知识图谱", "检索", "搜索", "查询", "资料管理",
    "文档管理", "文件管理", "长期记忆", "短期记忆", "工作空间", "工作台",
    "资源管理", "资源租约", "资源释放", "释放失败", "生命周期", "故障恢复", "失败恢复",
    "失败", "重试", "必须",
    "并发控制", "权限管理", "关系协商", "关系解除", "自治单元", "组合执行",
    "向量检索", "全文检索", "语义检索", "全文搜索", "模型调用", "本地模型",
    "引用来源", "证据来源", "事实推断", "保存确认", "模板管理", "每日工作",
    "用户界面", "单窗口", "编辑器状态", "数据同步", "外部文件", "索引状态",
    "索引构建", "内容索引", "数据库", "工作流", "项目管理", "风险管理",
    "项目风险", "电磁辐射", "火星殖民", "市场行情", "蛋糕配方",
})


def _segment_cjk(run: str) -> list[str]:
    """Longest-match segmentation with conservative unknown-word fallback."""
    text = str(run or "")
    if not text:
        return []
    lexicon = sorted((word for word in _CJK_CONCEPTS if word in text),
                     key=lambda word: (-len(word), word))
    result: list[str] = []
    cursor = 0
    while cursor < len(text):
        match = next((word for word in lexicon if text.startswith(word, cursor)), None)
        if match:
            result.append(match)
            cursor += len(match)
            continue
        # Accumulate adjacent unknown characters as one opaque concept. This
        # deliberately prefers a false negative over a false positive.
        end = cursor + 1
        while end < len(text) and not any(text.startswith(word, end) for word in lexicon):
            end += 1
        result.append(text[cursor:end])
        cursor = end
    return result


def _concept_terms(query: str) -> tuple[list[str], list[str]]:
    """Return semantic concept units and ASCII terms for strict coverage."""
    concepts: list[str] = []
    for run in re.findall(r"[㐀-鿿]+", str(query or "")):
        for concept in _segment_cjk(run):
            if concept not in _CJK_STOPWORDS and concept not in concepts:
                concepts.append(concept)
    words: list[str] = []
    for token in re.findall(r"[A-Za-z0-9_]{2,}", str(query or "")):
        value = token.casefold()
        if value not in words:
            words.append(value)
    return concepts, words


def _relevance(query: str, row: dict[str, Any]) -> tuple[bool, float]:
    q = str(query or "").strip().casefold()
    text = " ".join(str(row.get(key) or "") for key in ("title", "heading", "content")).casefold()
    if not q or not text:
        return False, 0.0
    exact_position = _positive_position(text, q)
    if exact_position >= 0:
        return True, 100.0 + len(q)

    concepts, words = _concept_terms(q)
    concept_hits = [piece for piece in concepts if _positive_position(text, piece) >= 0]
    word_hits = [piece for piece in words if _positive_position(text, piece) >= 0]

    # Every independently segmented concept must be evidenced. In particular,
    # two overlapping bigrams from one Chinese word can no longer masquerade
    # as two concepts (e.g. 知识库 must not satisfy 知识库检索 by itself).
    required_concepts = len(concepts)
    if required_concepts and len(concept_hits) != required_concepts:
        return False, 0.0
    # Preserve the existing broad lexical behavior for ASCII queries: at least
    # one meaningful token is enough. The strict all-concept rule specifically
    # prevents Chinese compound topics from matching on one overlapping fragment.
    if words and not word_hits:
        return False, 0.0
    if not concepts and not words:
        return False, 0.0

    score = float(len(concept_hits) * 24 + len(word_hits) * 16)
    # Exact concept coverage is accepted even when concepts occur in separate
    # sentences/chunks only if this candidate chunk itself contains them.
    return True, score


def _split_long_text(text: str, max_chars: int = 900) -> list[str]:
    """Split a large paragraph without losing heading context."""
    remaining = str(text or "").strip()
    pieces: list[str] = []
    while len(remaining) > max_chars:
        window = remaining[:max_chars]
        cut = max(
            window.rfind("\n"), window.rfind("。"), window.rfind("；"),
            window.rfind("！"), window.rfind("？"), window.rfind(". "),
        )
        cut = cut + 1 if cut >= max_chars // 3 else max_chars
        pieces.append(remaining[:cut].strip())
        remaining = remaining[cut:].lstrip()
    if remaining:
        pieces.append(remaining)
    return [piece for piece in pieces if piece]


def _snippet(text: str, query: str, limit: int = 180) -> str:
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    tokens = _query_terms(query)
    position = -1
    for token in tokens + [str(query or "").strip()]:
        if token:
            position = _positive_position(value, token)
            if position >= 0:
                break
    if position < 0:
        return value[:limit].rstrip() + "…"
    start = max(0, position - limit // 3)
    end = min(len(value), start + limit)
    if end - start < limit:
        start = max(0, end - limit)
    return ("…" if start else "") + value[start:end].strip() + ("…" if end < len(value) else "")


def _split_markdown(text: str) -> list[dict[str, str]]:
    """Split on headings/paragraphs while retaining the current heading path."""
    chunks: list[dict[str, str]] = []
    headings: list[tuple[int, str]] = []
    paragraph: list[str] = []

    def flush() -> None:
        body = "\n".join(paragraph).strip()
        paragraph.clear()
        if body:
            heading_path = " / ".join(h for _, h in headings)
            for piece in _split_long_text(body):
                chunks.append({"heading": heading_path, "content": piece})

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        match = _HEADING.match(line)
        if match:
            flush()
            level, title = len(match.group(1)), match.group(2).strip()
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, title))
        elif not line.strip():
            flush()
        else:
            paragraph.append(line.rstrip())
    flush()
    return chunks



def _block_type(content: str) -> str:
    stripped = str(content or "").lstrip()
    if stripped.startswith("```") or "\n```" in stripped:
        return "code"
    if stripped.startswith("|") or "\n|" in stripped:
        return "table"
    lines = [line.lstrip() for line in stripped.splitlines() if line.strip()]
    if lines and all(line.startswith(("- ", "* ", "+ ")) or re.match(r"^\d+[.)]\s", line) for line in lines):
        return "list"
    return "paragraph"


def _chunk_markdown(text: str) -> list[dict[str, Any]]:
    source = str(text or "")
    chunks = _split_markdown(source)
    result: list[dict[str, Any]] = []
    cursor = 0
    for chunk in chunks:
        content = chunk["content"]
        start = source.find(content, cursor)
        if start < 0:
            start = source.find(content)
        if start < 0:
            start = cursor
        end = min(len(source), start + len(content))
        cursor = end
        result.append({
            "heading": chunk["heading"],
            "content": content,
            "blockType": _block_type(content),
            "charStart": start,
            "charEnd": end,
        })
    return result


class LocalKnowledgeService:
    """SQLite FTS5-backed index for either notes or reference knowledge.

    The composition root supplies separate database paths for the two source
    domains. This service never edits a source file and always closes its
    short-lived SQLite connections explicitly.
    """

    def __init__(
        self,
        db_path: str | Path,
        standardizer: MarkdownStandardizationService | None = None,
        *,
        source_kind: str = "reference",
        collection_id: str = "default",
    ):
        if source_kind not in SOURCE_KINDS:
            raise ValueError("invalid knowledge source kind")
        self.standardizer = standardizer or MarkdownStandardizationService()
        self.db_path = Path(db_path).expanduser().resolve()
        self.source_kind = source_kind
        self.collection_id = str(collection_id or "default")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @contextmanager
    def _db(self):
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("""CREATE TABLE IF NOT EXISTS knowledge_sources (
                source_id TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL, content_hash TEXT NOT NULL,
                mtime_ns INTEGER NOT NULL, indexed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                source_kind TEXT NOT NULL DEFAULT 'reference',
                collection_id TEXT NOT NULL DEFAULT 'default',
                canonical_id TEXT, document_id TEXT, revision INTEGER,
                parser_version TEXT NOT NULL DEFAULT 'plain:1',
                chunker_version TEXT NOT NULL DEFAULT 'markdown:2'
            )""")
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(knowledge_sources)")}
            migrations = {
                "source_kind": "TEXT NOT NULL DEFAULT 'reference'",
                "collection_id": "TEXT NOT NULL DEFAULT 'default'",
                "canonical_id": "TEXT",
                "document_id": "TEXT",
                "revision": "INTEGER",
                "parser_version": "TEXT NOT NULL DEFAULT 'plain:1'",
                "chunker_version": "TEXT NOT NULL DEFAULT 'markdown:2'",
            }
            for name, declaration in migrations.items():
                if name not in columns:
                    conn.execute(f"ALTER TABLE knowledge_sources ADD COLUMN {name} {declaration}")
            conn.execute("""CREATE TABLE IF NOT EXISTS knowledge_chunks (
                chunk_id TEXT PRIMARY KEY, source_id TEXT NOT NULL,
                ordinal INTEGER NOT NULL, heading TEXT NOT NULL, content TEXT NOT NULL,
                block_type TEXT NOT NULL DEFAULT 'paragraph',
                char_start INTEGER NOT NULL DEFAULT 0, char_end INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(source_id) REFERENCES knowledge_sources(source_id) ON DELETE CASCADE
            )""")
            cols = {r[1] for r in conn.execute("PRAGMA table_info(knowledge_chunks)")}
            if "block_type" not in cols: conn.execute("ALTER TABLE knowledge_chunks ADD COLUMN block_type TEXT NOT NULL DEFAULT 'paragraph'")
            if "char_start" not in cols: conn.execute("ALTER TABLE knowledge_chunks ADD COLUMN char_start INTEGER NOT NULL DEFAULT 0")
            if "char_end" not in cols: conn.execute("ALTER TABLE knowledge_chunks ADD COLUMN char_end INTEGER NOT NULL DEFAULT 0")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_source ON knowledge_chunks(source_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_sources_document ON knowledge_sources(document_id)")
            conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(chunk_id UNINDEXED, title, heading, content, tokenize='unicode61')")
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _read(path: Path) -> str:
        return path.read_text(encoding="utf-8-sig", errors="replace")

    def _write_source(
        self,
        *,
        source_id: str,
        path: str,
        title: str,
        text: str,
        mtime_ns: int,
        canonical_id: str,
        document_id: str | None = None,
        revision: int | None = None,
        parser_version: str = _PARSER_PLAIN,
        chunker_version: str = _CHUNKER_VERSION,
    ) -> dict[str, Any]:
        digest = _hash(f"v{_INDEX_VERSION}:{parser_version}:{chunker_version}:{text}")
        with self._db() as conn:
            old = conn.execute(
                "SELECT source_id,content_hash,parser_version,chunker_version FROM knowledge_sources WHERE source_id=? OR path=?",
                (source_id, path),
            ).fetchone()
            if old and old["content_hash"] == digest and old["parser_version"] == parser_version and old["chunker_version"] == chunker_version:
                conn.execute(
                    """UPDATE knowledge_sources
                       SET title=?, path=?, mtime_ns=?, source_kind=?, collection_id=?,
                           canonical_id=?, document_id=?, revision=?, parser_version=?, chunker_version=?, indexed_at=CURRENT_TIMESTAMP
                       WHERE source_id=?""",
                    (title, path, mtime_ns, self.source_kind, self.collection_id,
                     canonical_id, document_id, revision, parser_version, chunker_version, old["source_id"]),
                )
                count = conn.execute(
                    "SELECT COUNT(*) FROM knowledge_chunks WHERE source_id=?", (old["source_id"],)
                ).fetchone()[0]
                return {"ok": True, "unchanged": True, "sourceId": old["source_id"], "chunks": count}

            if old:
                conn.execute(
                    "DELETE FROM knowledge_fts WHERE chunk_id IN (SELECT chunk_id FROM knowledge_chunks WHERE source_id=?)",
                    (old["source_id"],),
                )
                conn.execute("DELETE FROM knowledge_chunks WHERE source_id=?", (old["source_id"],))
                conn.execute("DELETE FROM knowledge_sources WHERE source_id=?", (old["source_id"],))

            chunks = _chunk_markdown(text) or [{"heading": "", "content": text.strip(), "blockType": "paragraph", "charStart": 0, "charEnd": len(text)}]
            conn.execute(
                """INSERT INTO knowledge_sources(
                       source_id,path,title,content_hash,mtime_ns,source_kind,collection_id,
                       canonical_id,document_id,revision,parser_version,chunker_version)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (source_id, path, title, digest, mtime_ns, self.source_kind, self.collection_id,
                 canonical_id, document_id, revision, parser_version, chunker_version),
            )
            for ordinal, chunk in enumerate(chunks):
                chunk_id = f"{source_id}:{ordinal}"
                conn.execute(
                    "INSERT INTO knowledge_chunks(chunk_id,source_id,ordinal,heading,content,block_type,char_start,char_end) VALUES(?,?,?,?,?,?,?,?)",
                    (chunk_id, source_id, ordinal, chunk["heading"], chunk["content"], chunk.get("blockType", "paragraph"), chunk.get("charStart", 0), chunk.get("charEnd", 0)),
                )
                conn.execute(
                    "INSERT INTO knowledge_fts(chunk_id,title,heading,content) VALUES(?,?,?,?)",
                    (chunk_id, title, chunk["heading"], chunk["content"]),
                )
        return {"ok": True, "unchanged": False, "sourceId": source_id, "title": title, "chunks": len(chunks)}

    def import_file(self, path: str | Path) -> dict[str, Any]:
        candidate = Path(path).expanduser().resolve(strict=True)
        if not candidate.is_file() or candidate.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError("仅支持导入本地 Markdown 和 TXT 文件")
        raw_text = self._read(candidate)
        text = self.standardizer.normalize(raw_text, candidate.suffix.lower().lstrip(".")).markdown
        if not text.strip():
            raise ValueError("文件没有可索引的文本内容")
        stat = candidate.stat()
        return self._write_source(
            source_id=_hash(str(candidate))[:24],
            path=str(candidate),
            title=candidate.stem,
            text=text,
            mtime_ns=stat.st_mtime_ns,
            canonical_id=str(candidate), parser_version=_PARSER_PLAIN, chunker_version=_CHUNKER_VERSION,
        )

    def import_text(self, title: str, text: str, *, source_path: str | None = None, parser_version: str = _PARSER_PLAIN) -> dict[str, Any]:
        """Index already-converted text as a reference source.

        This is the host/plugin handoff for Word/WPS import: conversion happens
        before this call and the original document is never modified.
        """
        normalized = self.standardizer.normalize(str(text or ""), "markdown").markdown
        if not normalized.strip():
            raise ValueError("转换后的文档没有可索引的文本内容")
        stable_path = str(source_path or f"import://{_hash(str(title) + normalized)[:24]}")
        return self._write_source(
            source_id=_hash(stable_path)[:24],
            path=stable_path,
            title=str(title or Path(stable_path).stem or "导入文档")[:512],
            text=normalized,
            mtime_ns=0,
            canonical_id=stable_path, parser_version=parser_version, chunker_version=_CHUNKER_VERSION,
        )

    def remove_document_sources(self, document_id: str, keep_source_id: str | None = None) -> int:
        with self._db() as conn:
            rows = conn.execute("SELECT source_id FROM knowledge_sources WHERE document_id=?", (str(document_id),)).fetchall()
        removed = 0
        for row in rows:
            if row["source_id"] != keep_source_id:
                self.remove_source(row["source_id"])
                removed += 1
        return removed

    def index_document(
        self,
        document_id: str,
        revision: int,
        title: str,
        text: str,
        path: str | None = None,
    ) -> dict[str, Any]:
        document_id = str(document_id)
        stable_path = str(Path(path).expanduser().resolve()) if path else f"note://{document_id}"
        canonical_id = stable_path
        normalized = self.standardizer.normalize(str(text or ""), "markdown").markdown
        if not normalized.strip():
            self.remove_document(document_id)
            return {"ok": True, "unchanged": False, "sourceId": _hash(document_id)[:24],
                    "chunks": 0, "documentId": document_id, "revision": int(revision)}
        if path:
            self.remove_document_sources(document_id, keep_source_id=_hash(canonical_id)[:24])
        return self._write_source(
            source_id=_hash(canonical_id)[:24],
            path=stable_path,
            title=str(title or Path(stable_path).stem or document_id)[:512],
            text=normalized,
            mtime_ns=0,
            canonical_id=canonical_id,
            document_id=document_id,
            revision=int(revision), parser_version=_PARSER_NOTE, chunker_version=_CHUNKER_VERSION,
        )

    def index_note_file(self, path: str | Path, title: str, text: str) -> dict[str, Any]:
        resolved = str(Path(path).expanduser().resolve())
        normalized = self.standardizer.normalize(str(text or ""), "markdown").markdown
        if not normalized.strip():
            return self.remove_source(_hash(resolved)[:24])
        return self._write_source(
            source_id=_hash(resolved)[:24], path=resolved,
            title=str(title or Path(resolved).stem)[:512], text=normalized,
            mtime_ns=0, canonical_id=resolved,
            parser_version=_PARSER_NOTE, chunker_version=_CHUNKER_VERSION,
        )

    def index_folder(
        self,
        folder: str | Path,
        recursive: bool = True,
        *,
        progress: Callable[[int, int, str], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        root = Path(folder).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("知识来源必须是本地文件夹")
        paths = root.rglob("*") if recursive else root.glob("*")
        candidates = sorted(p for p in paths if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
        results, errors, skipped = [], [], []
        total = len(candidates)
        for done, path in enumerate(candidates, 1):
            if cancelled and cancelled():
                return {
                    "ok": False, "cancelled": True, "folder": str(root),
                    "scanned": total, "processed": done - 1,
                    "indexed": sum(not x.get("unchanged") for x in results),
                    "unchanged": sum(bool(x.get("unchanged")) for x in results),
                    "skipped": skipped, "errors": errors,
                }
            if progress:
                progress(done - 1, total, str(path))
            try:
                results.append(self.import_file(path))
            except ValueError as exc:
                if str(exc) == "文件没有可索引的文本内容":
                    skipped.append({"path": str(path), "reason": "文件为空或不含可索引文本"})
                else:
                    errors.append({"path": str(path), "error": str(exc)})
            except OSError as exc:
                errors.append({"path": str(path), "error": str(exc)})
            except Exception as exc:  # A damaged file must not abort the whole folder.
                errors.append({"path": str(path), "error": str(exc)})
        if progress:
            progress(total, total, "")
        removed = 0
        if not errors:
            removed = self.prune_knowledge_sources_under(
                root, candidates, recursive=recursive)
        return {
            "ok": not errors, "cancelled": False, "folder": str(root), "scanned": total,
            "processed": total,
            "indexed": sum(not x.get("unchanged") for x in results),
            "unchanged": sum(bool(x.get("unchanged")) for x in results),
            "removed": removed, "skipped": skipped, "errors": errors,
        }

    def search(self, query: str, limit: int = 5) -> dict[str, Any]:
        query = str(query or "").strip()
        if not query:
            return {"ok": True, "results": []}
        limit = max(1, min(int(limit), 20))
        # FTS5 MATCH has a query grammar. Quoting tokens makes user prose safe
        # and reduces accidental syntax errors; terms are ORed for recall.
        tokens = _query_terms(query)
        if not tokens:
            tokens = [query[:40]]
        match = " OR ".join('"' + t.replace('"', '""') + '"' for t in tokens[:16])
        try:
            with self._db() as conn:
                rows = conn.execute("""SELECT s.source_id,s.path,s.title,s.source_kind,s.collection_id,
                    s.document_id,s.revision,c.heading,c.content,c.block_type,c.char_start,c.char_end,bm25(knowledge_fts) AS rank
                    FROM knowledge_fts f JOIN knowledge_chunks c ON c.chunk_id=f.chunk_id
                    JOIN knowledge_sources s ON s.source_id=c.source_id
                    WHERE knowledge_fts MATCH ? ORDER BY rank LIMIT ?""", (match, max(limit * 4, 20))).fetchall()
        except sqlite3.OperationalError:
            rows = []
        ranked = self._rank_rows(rows, query)
        if not ranked:
            # SQLite's unicode61 tokenizer stores a Chinese run as one token, so
            # a compound topic can miss the chunk that mentions its concepts
            # separately. Scan by concept coverage instead of giving up.
            ranked = self._rank_rows(self._concept_scan_rows(query, limit), query)
        return {"ok": True, "results": ranked[:limit]}

    def _rank_rows(self, rows, query: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for row in rows:
            items.append({
                "sourceId": row["source_id"], "path": row["path"], "title": row["title"],
                "sourceKind": row["source_kind"], "collectionId": row["collection_id"],
                "documentId": row["document_id"], "revision": row["revision"],
                "heading": row["heading"], "content": row["content"],
                "blockType": row["block_type"], "charStart": row["char_start"],
                "charEnd": row["char_end"],
                "snippet": _snippet(row["content"], query), "rank": row["rank"],
            })

        # Aggregate coverage at source/document scope, then return only chunks
        # that contribute at least one requested concept. This supports a
        # document whose concepts are discussed in separate paragraphs while
        # preventing a different document with only one concept from matching.
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for item in items:
            key = (str(item.get("sourceId") or ""),
                   str(item.get("documentId") or item.get("path") or ""))
            grouped.setdefault(key, []).append(item)

        concepts, words = _concept_terms(query)
        ranked: list[dict[str, Any]] = []
        for group in grouped.values():
            aggregate = {
                "title": group[0].get("title", ""),
                "heading": " ".join(str(x.get("heading") or "") for x in group),
                "content": " ".join(str(x.get("content") or "") for x in group),
            }
            aggregate_ok, aggregate_score = _relevance(query, aggregate)
            for item in group:
                accepted, relevance = _relevance(query, item)
                if not accepted and aggregate_ok:
                    local_text = " ".join(str(item.get(k) or "")
                                           for k in ("title", "heading", "content")).casefold()
                    local_hits = sum(_positive_position(local_text, term) >= 0
                                     for term in (*concepts, *words))
                    if local_hits:
                        accepted = True
                        relevance = aggregate_score + local_hits * 3
                if accepted:
                    item["relevance"] = relevance
                    ranked.append(item)
        ranked.sort(key=lambda item: item["relevance"], reverse=True)
        return ranked

    def _concept_scan_rows(self, query: str, limit: int):
        """Literal concept scan ranked by how many concepts the chunk covers."""
        concepts, words = _concept_terms(query)
        terms = [*concepts[:8], *words[:4]]
        if not terms:
            return []
        hit = "(s.title LIKE ? OR c.heading LIKE ? OR c.content LIKE ?)"
        params: list[str] = []
        score_parts: list[str] = []
        for term in terms:
            pattern = "%" + term.replace("%", "\\%").replace("_", "\\_") + "%"
            params.extend([pattern, pattern, pattern])
            score_parts.append(f"(CASE WHEN {hit} THEN 1 ELSE 0 END)")
        where = " OR ".join([hit] * len(terms))
        coverage = " + ".join(score_parts)
        sql = f"""SELECT * FROM (
            SELECT s.source_id,s.path,s.title,s.source_kind,s.collection_id,
                s.document_id,s.revision,c.heading,c.content,c.block_type,
                c.char_start,c.char_end,0.0 AS rank,({coverage}) AS coverage
            FROM knowledge_chunks c JOIN knowledge_sources s ON s.source_id=c.source_id
            WHERE {where}
        ) WHERE coverage >= 1 ORDER BY coverage DESC, title LIMIT ?"""
        try:
            with self._db() as conn:
                return conn.execute(sql, (*params, *params, max(limit * 8, 60))).fetchall()
        except sqlite3.OperationalError:
            return []

    def list_sources(self) -> dict[str, Any]:
        with self._db() as conn:
            rows = conn.execute("""SELECT s.source_id,s.path,s.title,s.content_hash,s.mtime_ns,
                s.source_kind,s.collection_id,s.document_id,s.revision,s.parser_version,s.chunker_version,
                COUNT(c.chunk_id) AS chunks FROM knowledge_sources s
                LEFT JOIN knowledge_chunks c ON c.source_id=s.source_id
                GROUP BY s.source_id ORDER BY s.title COLLATE NOCASE""").fetchall()
        return {"ok": True, "sources": [dict(r) for r in rows]}

    def remove_source(self, source_id: str) -> dict[str, Any]:
        with self._db() as conn:
            row = conn.execute(
                "SELECT source_id,path,title FROM knowledge_sources WHERE source_id=?",
                (str(source_id),),
            ).fetchone()
            if not row:
                return {"ok": False, "error": "source_not_found"}
            conn.execute(
                "DELETE FROM knowledge_fts WHERE chunk_id IN (SELECT chunk_id FROM knowledge_chunks WHERE source_id=?)",
                (row["source_id"],),
            )
            conn.execute("DELETE FROM knowledge_chunks WHERE source_id=?", (row["source_id"],))
            conn.execute("DELETE FROM knowledge_sources WHERE source_id=?", (row["source_id"],))
        # Only the index is deleted; the original author file is never removed.
        return {"ok": True, "sourceId": row["source_id"], "path": row["path"], "fileDeleted": False}

    def remove_document(self, document_id: str) -> dict[str, Any]:
        return self.remove_source(_hash(str(document_id))[:24])

    def prune_sources_under(self, root: str, keep_paths) -> int:
        root_path = str(Path(root).expanduser().resolve())
        prefix = root_path.rstrip("\\/") + "\\"
        keep = {str(Path(path).expanduser().resolve()) for path in keep_paths}
        with self._db() as conn:
            rows = conn.execute("SELECT source_id,path FROM knowledge_sources WHERE source_kind=? AND path LIKE ?", ("note", prefix + "%")).fetchall()
        removed = 0
        for row in rows:
            if row["path"] not in keep:
                self.remove_source(row["source_id"])
                removed += 1
        return removed

    def prune_knowledge_sources_under(self, root: str | Path, keep_paths,
                                      *, recursive: bool = True) -> int:
        """Remove stale index rows for one explicitly indexed folder only."""
        root_path = Path(root).expanduser().resolve()
        keep = {str(Path(path).expanduser().resolve()) for path in keep_paths}
        with self._db() as conn:
            rows = conn.execute(
                "SELECT source_id,path FROM knowledge_sources WHERE source_kind=?",
                ("reference",)).fetchall()
        removed = 0
        for row in rows:
            candidate = Path(str(row["path"])).expanduser().resolve()
            in_scope = (root_path in candidate.parents if recursive
                        else candidate.parent == root_path)
            if in_scope and str(candidate) not in keep:
                if self.remove_source(row["source_id"]).get("ok"):
                    removed += 1
        return removed

    def prune_sources_outside(self, root: str, keep_paths) -> int:
        """Drop note sources that do not belong to the active workspace.

        Workspace switching must never leave the previous workspace retrievable.
        Only index rows are deleted; author files are never touched.
        """
        root_path = str(Path(root).expanduser().resolve())
        prefix = root_path.rstrip("\\/") + "\\"
        keep = {str(Path(path).expanduser().resolve()) for path in keep_paths}
        with self._db() as conn:
            rows = conn.execute(
                "SELECT source_id,path FROM knowledge_sources WHERE source_kind=?",
                ("note",)).fetchall()
        removed = 0
        for row in rows:
            path = str(row["path"])
            inside = path.startswith(prefix)
            if inside and path in keep:
                continue
            if self.remove_source(row["source_id"]).get("ok"):
                removed += 1
        return removed

    def prune_all_note_sources(self) -> int:
        """Remove every note source when no workspace scope is configured."""
        with self._db() as conn:
            rows = conn.execute(
                "SELECT source_id FROM knowledge_sources WHERE source_kind=?",
                ("note",)).fetchall()
        removed = 0
        for row in rows:
            if self.remove_source(row["source_id"]).get("ok"):
                removed += 1
        return removed

    def organize_fragments(self, min_shared_terms: int = 2, limit: int = 200) -> dict[str, Any]:
        """Suggest topic groups for indexed fragments; never moves/rewrites files."""
        limit = max(2, min(int(limit), 1000))
        with self._db() as conn:
            rows = conn.execute("""SELECT c.chunk_id,c.source_id,s.path,s.title,c.heading,c.content
                FROM knowledge_chunks c JOIN knowledge_sources s ON s.source_id=c.source_id
                ORDER BY s.title,c.ordinal LIMIT ?""", (limit,)).fetchall()
        items = [dict(r) for r in rows]
        term_sets = [_terms(" ".join((x["title"], x["heading"], x["content"]))) for x in items]
        parent = list(range(len(items)))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        min_shared_terms = max(1, min(int(min_shared_terms), 10))
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                shared = term_sets[i] & term_sets[j]
                if len(shared) >= min_shared_terms:
                    # Avoid grouping tiny fragments solely on common boilerplate.
                    if len(shared) / max(1, len(term_sets[i] | term_sets[j])) >= 0.08:
                        union(i, j)
        groups: dict[int, list[int]] = {}
        for i in range(len(items)):
            groups.setdefault(find(i), []).append(i)
        suggestions = []
        for members in groups.values():
            if len(members) < 2:
                continue
            common = set.intersection(*(term_sets[i] for i in members)) if members else set()
            label = "、".join(sorted(common, key=lambda x: (-len(x), x))[:3]) or "相关片段"
            suggestions.append({
                "suggestedTopic": label,
                "count": len(members),
                "fragments": [{
                    "sourceId": items[i]["source_id"], "path": items[i]["path"],
                    "title": items[i]["title"], "heading": items[i]["heading"],
                    "preview": items[i]["content"][:240],
                } for i in members],
            })
        suggestions.sort(key=lambda g: (-g["count"], g["suggestedTopic"]))
        return {"ok": True, "method": "lexical-overlap-suggestions", "groups": suggestions,
                "note": "这是待作者确认的主题归组建议，不会移动、合并或修改原始文章。语义聚类可在后续接入本地 Embedding。"}
