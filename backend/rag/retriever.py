from __future__ import annotations

import re
from typing import Any

from config import settings
from rag import bm25_store
from rag import query_analyzer
from rag import tuning
from rag.vectorstore import search_with_filter
from rag.reranker import rerank


GENE_RE = re.compile(r"\b[A-Z][A-Za-z0-9]*\d+[A-Za-z0-9]*\b")
SPECIES_RE = re.compile(r"\b[A-Z][a-z]{2,}\s+[a-z]{3,}\b")

_default_global = tuning.TUNING_CONFIG["global"]
vector_weight_default: float = _default_global["vector_weight"]
bm25_weight_default: float = _default_global["bm25_weight"]
bm25_rank_cutoff_default: int = _default_global.get("bm25_rank_cutoff", 5)
distance_threshold_default: float = _default_global["distance_threshold"]


def _extract_query_entities(query: str) -> list[str]:
    out: list[str] = []
    for m in GENE_RE.finditer(query):
        out.append(m.group(0))
    for m in SPECIES_RE.finditer(query):
        out.append(m.group(0))
    return out


def _normalize_meta_filters(where: dict | None) -> dict:
    if not where:
        return {}
    flat: dict[str, Any] = {}
    for k, v in where.items():
        if v is None or v == "":
            continue
        flat[k] = v
    return flat


def _rrf_fuse(
    vector_hits: list[dict],
    bm25_hits: list[tuple[str, float]],
    chunk_lookup,
    vector_weight: float,
    bm25_weight: float,
    k_rrf: int,
    bm25_rank_cutoff: int = 5,
    doc_type_boost_enabled: bool = False,
) -> list[dict]:
    """RRF 融合 + BM25 rank 阈值过滤 + 文档类型 boost。

    流程：
      1. 对 bm25_hits 应用 rank 阈值（rank > bm25_rank_cutoff 的丢弃）
      2. 对剩余 bm25_hits 按 source 类型应用 boost 系数
      3. RRF 融合（两路加权 rank 倒数）
    """
    filtered_bm25: list[tuple[str, float]] = []
    for rank_idx, (cid, raw_score) in enumerate(bm25_hits, start=1):
        if rank_idx > bm25_rank_cutoff:
            break
        if doc_type_boost_enabled:
            ch = chunk_lookup(cid)
            if ch is not None:
                src = ch.get("metadata", {}).get("source", "")
                boost = tuning.resolve_doc_type_boost(src)
                raw_score = raw_score * boost
        filtered_bm25.append((cid, raw_score))

    fused: dict[str, dict] = {}

    # 归一化 BM25 分数（让 boost 影响融合结果）
    max_bm25 = max((s for _, s in filtered_bm25), default=1.0) or 1.0

    for rank, hit in enumerate(vector_hits, start=1):
        cid = hit["id"]
        score = vector_weight * (1.0 / (k_rrf + rank))
        fused[cid] = {
            "id": cid,
            "content": hit["content"],
            "metadata": hit["metadata"],
            "vector_rank": rank,
            "vector_score_raw": hit.get("distance"),
            "rrf_score": score,
            "from_vector": True,
            "from_bm25": False,
        }

    for rank, (cid, bm25_score) in enumerate(filtered_bm25, start=1):
        bm25_norm = bm25_score / max_bm25  # 归一化到 0-1
        bm25_rrf = bm25_weight * bm25_norm * (1.0 / (k_rrf + rank))
        if cid in fused:
            fused[cid]["rrf_score"] += bm25_rrf
            fused[cid]["from_bm25"] = True
            fused[cid]["bm25_score_raw"] = bm25_score
        else:
            ch = chunk_lookup(cid)
            if ch is None:
                continue
            fused[cid] = {
                "id": cid,
                "content": ch["content"],
                "metadata": ch["metadata"],
                "bm25_rank": rank,
                "bm25_score_raw": bm25_score,
                "rrf_score": bm25_rrf,
                "from_vector": False,
                "from_bm25": True,
            }

    return sorted(fused.values(), key=lambda x: x["rrf_score"], reverse=True)


def retrieve(
    query: str,
    top_k: int = None,
    where: dict | None = None,
    use_hybrid: bool = True,
    vector_weight: float = None,
    bm25_weight: float = None,
    k_rrf: int = None,
    candidate_k: int = None,
    distance_threshold: float = None,
    use_rerank: bool = None,
    rerank_top_n: int | None = None,
    min_bm25_score: float = None,
    bm25_rank_cutoff: int = None,
    query_feature_routing: bool = False,
    doc_type_boost_enabled: bool = False,
) -> list[dict]:
    """检索主入口。

    关键参数（按功能分组）：

    **基础参数**：
      - top_k: 返回文档数
      - where: metadata 过滤条件

    **检索模式**：
      - use_hybrid: 是否启用 BM25 + Vector 双路召回 + RRF
      - use_rerank: 是否用 BGE-Reranker 对 top-N 候选重排

    **权重**：
      - vector_weight / bm25_weight: RRF 双路权重（默认 0.5/0.5，可被 tuning.global 改）
      - min_bm25_score: BM25 绝对分数阈值，低于此值的召回丢弃
      - k_rrf: RRF 公式中的 k 常数

    **调优开关**（对应 docs/面试用.md 第八章）：
      - query_feature_routing: True 时调 query_analyzer.analyze_query()，
        根据 length_bucket / species / proper_nouns 动态决定 use_hybrid / use_rerank
      - doc_type_boost_enabled: True 时按 source 文件类型（PDF/MD/HTML）给 BM25 分数乘 boost
        （PDF 1.2, MD 0.9, HTML 1.0）
    """
    if vector_weight is None:
        vector_weight = vector_weight_default
    if bm25_weight is None:
        bm25_weight = bm25_weight_default
    if k_rrf is None:
        k_rrf = _default_global["k_rrf"]
    if candidate_k is None:
        candidate_k = _default_global["candidate_k"]
    if min_bm25_score is None:
        min_bm25_score = 0.0
    if bm25_rank_cutoff is None:
        bm25_rank_cutoff = bm25_rank_cutoff_default
    if distance_threshold is None:
        distance_threshold = distance_threshold_default
    if use_rerank is None:
        use_rerank = _default_global["use_rerank_default"]
    k = top_k or settings.TOP_K_RESULTS
    where_norm = _normalize_meta_filters(where)

    if query_feature_routing:
        features = query_analyzer.analyze_query(query)
        cfg = tuning.get_tuning()
        use_hybrid = query_analyzer.should_use_hybrid(features, cfg)
        if not use_rerank:
            use_rerank = query_analyzer.should_use_rerank(features, cfg)

    if use_rerank:
        n = max(candidate_k, (rerank_top_n or settings.RERANK_TOP_N) * 4)
    else:
        n = max(candidate_k, k * 3)

    if use_hybrid:
        try:
            vector_hits_raw = search_with_filter(query, top_k=n, where=where_norm or None)
        except Exception:
            vector_hits_raw = []
        try:
            bm25_hits = bm25_store.search(query, top_k=n, where=where_norm or None)
        except Exception:
            bm25_hits = []
    else:
        vector_hits_raw = search_with_filter(query, top_k=n, where=where_norm or None)
        bm25_hits = []

    vector_hits = [
        {
            "id": h.get("id") or f"v_{i}",
            "content": h["content"],
            "metadata": h["metadata"],
            "distance": h.get("distance", 0.0),
        }
        for i, h in enumerate(vector_hits_raw)
    ]

    if not bm25_hits:
        fused = vector_hits
    else:
        lookup = lambda cid: bm25_store.get_chunk(cid)
        fused = _rrf_fuse(
            vector_hits=vector_hits,
            bm25_hits=bm25_hits,
            chunk_lookup=lookup,
            vector_weight=vector_weight if vector_hits else 0.0,
            bm25_weight=bm25_weight if bm25_hits else 0.0,
            k_rrf=k_rrf,
            bm25_rank_cutoff=bm25_rank_cutoff,
            doc_type_boost_enabled=doc_type_boost_enabled,
        )

    if not use_hybrid and distance_threshold is not None:
        fused = [r for r in fused if r.get("distance", 0.0) < distance_threshold]

    final_top_k = rerank_top_n if (use_rerank and rerank_top_n) else k

    if use_rerank and fused:
        fused = rerank(query, fused, top_n=final_top_k)
        fused = fused[:final_top_k]

    out: list[dict] = []
    for r in fused[:final_top_k]:
        item = {
            "content": r["content"],
            "metadata": r["metadata"],
            "rrf_score": r.get("rrf_score"),
            "from_vector": r.get("from_vector", False),
            "from_bm25": r.get("from_bm25", False),
        }
        if "vector_rank" in r:
            item["vector_rank"] = r["vector_rank"]
        if "bm25_rank" in r:
            item["bm25_rank"] = r["bm25_rank"]
        if "vector_score_raw" in r:
            item["distance"] = r["vector_score_raw"]
        out.append(item)
    return out


def format_context(retrieved_docs: list[dict]) -> str:
    if not retrieved_docs:
        return ""
    parts: list[str] = []
    for i, doc in enumerate(retrieved_docs, 1):
        meta = doc.get("metadata", {}) or {}
        source = meta.get("source", "未知来源")
        page = meta.get("page_num")
        page_str = f" p.{page}" if page else ""
        score = doc.get("rrf_score")
        score_str = f" (RRF={score:.4f})" if score is not None else ""
        parts.append(
            f"[参考资料 {i}] (来源: {source}{page_str}){score_str}\n{doc['content']}"
        )
    return "\n\n---\n\n".join(parts)


def suggest_filters(query: str) -> dict:
    if not query:
        return {}
    ents = _extract_query_entities(query)
    if not ents:
        return {}
    return {"entities": {"$in": ents}}
