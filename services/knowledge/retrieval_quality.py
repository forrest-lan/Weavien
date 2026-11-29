"""Optional local BGE reranking for evidence selection.

No model is loaded or downloaded unless WEAVIEN_RERANKER_PATH points to an
existing local directory. A failed model must not manufacture relevance scores.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def rerank(query: str, rows: list[dict[str, Any]], *, model_path: str | None = None,
           threshold: float | None = None) -> tuple[list[dict[str, Any]], str]:
    path = str(model_path if model_path is not None else os.environ.get('WEAVIEN_RERANKER_PATH', '')).strip()
    if not path:
        return rows, 'lexical'
    if not Path(path).is_dir():
        return rows, 'lexical_model_unavailable'
    if not rows:
        return [], 'reranked'
    try:
        from FlagEmbedding import FlagReranker
        # Lazy loading, cached by model directory to avoid repeated CPU initialization.
        model = _model(path, FlagReranker)
        pairs = [[query, (str(row.get('heading') or '') + '\n' + str(row.get('content') or ''))[:2000]] for row in rows]
        scores = model.compute_score(pairs)
        if isinstance(scores, (int, float)):
            scores = [scores]
        if len(scores) != len(rows):
            raise ValueError('reranker_score_count_mismatch')
        ranked = []
        for row, score in zip(rows, scores):
            score = float(score)
            if threshold is None or score >= threshold:
                ranked.append({**row, 'rerankScore': score})
        ranked.sort(key=lambda row: row['rerankScore'], reverse=True)
        return ranked, 'reranked'
    except Exception:
        # Do not invent scores on failure. Report explicit fallback mode.
        return rows, 'lexical_rerank_failed'


_MODELS: dict[str, object] = {}

def _model(path: str, factory):
    if path not in _MODELS:
        _MODELS[path] = factory(path, use_fp16=False)
    return _MODELS[path]
