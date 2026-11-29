# Knowledge Retrieval 2.0 — Stage 1

This build is a tested incremental change, **not** completion of the RAG 2.0 roadmap.

Implemented:
- SQLite lexical retrieval continues to be the source-compatible fallback.
- Knowledge retrieval now asks SQLite for a wider candidate pool (max 20).
- Optional BGE `FlagEmbedding.FlagReranker` CPU reranking of candidates, lazily loaded from an **existing local directory** specified by `WEAVIEN_RERANKER_PATH`.
- A failed/unconfigured model falls back to lexical ranking, without fabricated relevance scores.
- `knowledge.search` reports `retrievalMethod`: `lexical`, `lexical_model_unavailable`, `lexical_rerank_failed`, or `reranked`.
- Added automated tests for fallback and provenance.

Optional environment setup (Windows PowerShell, after installing an appropriate compatible FlagEmbedding version):

```powershell
$env:WEAVIEN_RERANKER_PATH = 'D:\RAG\models\bge-reranker-large'
python app.py
```

No models or Python dependencies are auto-downloaded. CPU BGE reranking may be slow.

Not yet implemented: BGE embedding-based semantic candidate recall, persistent vector indexing, calibrated evidence sufficiency gate, claim-level citation verification. These remain next milestones; a rerank score is **not** proof that the snippet supports an answer.

Run `python -m pytest -q` to verify the current stage.
