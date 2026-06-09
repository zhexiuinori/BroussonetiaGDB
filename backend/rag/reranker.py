from __future__ import annotations

from sentence_transformers import CrossEncoder

from config import settings

_model: CrossEncoder | None = None


def get_rerank_model() -> CrossEncoder:
    global _model
    if _model is None:
        _model = CrossEncoder(settings.RERANK_MODEL, max_length=512)
    return _model


def rerank(query: str, candidates: list[dict], top_n: int | None = None) -> list[dict]:
    if not candidates:
        return []
    n = top_n if top_n is not None else settings.RERANK_TOP_N
    model = get_rerank_model()

    pairs = [[query, c.get("content", "")] for c in candidates]
    scores = model.predict(pairs, show_progress_bar=False, batch_size=16)

    for c, s in zip(candidates, scores):
        c["rerank_score"] = float(s)

    sorted_candidates = sorted(candidates, key=lambda x: x["rerank_score"], reverse=True)
    return sorted_candidates[:n]
