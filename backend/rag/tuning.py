"""检索调优配置中心。

把所有"调优旋钮"集中到一处，避免散落在 retriever.py / evaluate_retrieval.py / ablation.py 各处。
设计原则：
  - 单一数据源 (Single Source of Truth)：所有调优参数都从 TUNING_CONFIG 读
  - 可热更新：调 get_tuning() / set_tuning() 改运行时配置
  - 可被 ablation 覆盖：ablation 脚本里临时改权重，不污染默认值

章节对应：docs/面试用.md 第八章"更合理的检索调优体系"。
"""
from __future__ import annotations

from copy import deepcopy
from threading import RLock
from typing import Any


TUNING_CONFIG: dict[str, Any] = {
    "global": {
        "vector_weight": 0.5,
        "bm25_weight": 0.5,
        "bm25_rank_cutoff": 5,
        "candidate_k": 20,
        "use_rerank_default": False,
        "distance_threshold": 0.7,
        "k_rrf": 60,
    },
    "query_features": {
        "length_buckets": {
            "short": {"max_chars": 10, "use_hybrid": False, "use_rerank": False},
            "medium": {"min_chars": 10, "max_chars": 30, "use_hybrid": False, "use_rerank": False},
            "long": {"min_chars": 30, "use_hybrid": True, "use_rerank": True},
        },
        "english_proper_nouns": {
            "min_count": 2,
            "use_hybrid": True,
        },
        "tech_terms": {
            "min_count": 1,
            "use_hybrid": True,
        },
        "species_name": {
            "use_hybrid": True,
        },
    },
    "doc_type_boost": {
        "pdf": 1.2,
        "md": 0.9,
        "html": 1.0,
        "docx": 1.0,
        "csv": 0.8,
        "xlsx": 0.8,
        "default": 1.0,
    },
    "ablation_overrides": {
        "A0": {"vector_weight": 1.0, "bm25_weight": 0.0, "use_rerank": False, "doc_type_boost_enabled": False},
        "A1": {"vector_weight": 0.7, "bm25_weight": 0.3, "use_rerank": False, "doc_type_boost_enabled": False},
        "A2": {"vector_weight": 0.7, "bm25_weight": 0.3, "bm25_rank_cutoff": 5, "use_rerank": False, "doc_type_boost_enabled": False},
        "A3": {"vector_weight": 0.7, "bm25_weight": 0.3, "bm25_rank_cutoff": 5, "use_rerank": True, "doc_type_boost_enabled": False},
        "A4": {"vector_weight": 0.7, "bm25_weight": 0.3, "bm25_rank_cutoff": 5, "use_rerank": True, "doc_type_boost_enabled": False, "query_feature_routing": True},
        "A5": {"vector_weight": 0.7, "bm25_weight": 0.3, "bm25_rank_cutoff": 5, "use_rerank": True, "doc_type_boost_enabled": True, "query_feature_routing": True},
    },
}

_lock = RLock()
_runtime_overlay: dict[str, Any] = {}


def get_tuning() -> dict[str, Any]:
    """返回运行时配置 = TUNING_CONFIG + 临时 overlay (ablation 用)。"""
    with _lock:
        merged = deepcopy(TUNING_CONFIG)
        for k, v in _runtime_overlay.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k].update(v)
            else:
                merged[k] = v
        return merged


def set_runtime_overlay(overlay: dict[str, Any]) -> None:
    """设置运行时 overlay（不修改 TUNING_CONFIG 本身）。ablation 脚本在循环里调这个切换配置。"""
    global _runtime_overlay
    with _lock:
        _runtime_overlay = deepcopy(overlay)


def clear_runtime_overlay() -> None:
    """清空运行时 overlay，恢复到 TUNING_CONFIG 默认值。"""
    global _runtime_overlay
    with _lock:
        _runtime_overlay = {}


def resolve_doc_type_boost(source: str | None) -> float:
    """根据 source 文件名后缀返回 BM25 boost 系数。

    >>> resolve_doc_type_boost("paper.pdf")
    1.2
    >>> resolve_doc_type_boost("guide.md")
    0.9
    >>> resolve_doc_type_boost("unknown.xyz")
    1.0
    """
    if not source:
        return TUNING_CONFIG["doc_type_boost"]["default"]
    s = source.lower()
    for ext, boost in TUNING_CONFIG["doc_type_boost"].items():
        if ext == "default":
            continue
        if s.endswith(f".{ext}"):
            return boost
    return TUNING_CONFIG["doc_type_boost"]["default"]


if __name__ == "__main__":
    import doctest
    doctest.testmod(verbose=True)
