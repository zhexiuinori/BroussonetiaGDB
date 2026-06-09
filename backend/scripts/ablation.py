"""Ablation 实验脚本：量化每个检索组件的单独贡献。

实验矩阵（A0→A5，每组在 A0 基础上叠加一个组件）：
  A0: vector only（baseline）                          → hit_rate/mrr
  A1: A0 + hybrid 0.7:0.3                            → Δhybrid 贡献
  A2: A1 + BM25 分数阈值 min_bm25_score=1.0          → Δ阈值 贡献
  A3: A2 + rerank                                     → Δrerank 贡献
  A4: A3 + query 特征调权                             → Δquery 调权 贡献
  A5: A4 + doc type boost                             → Δdoc type boost 贡献

输出：
  - 控制台：6 组实验 × 3 难度 = 18 个聚合指标
  - backend/ablation_report.json：完整 per-query 详情 + 阶段贡献

章节对应：docs/面试用.md 第八章"更合理的检索调优体系"。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from rag import tuning
from rag.retriever import retrieve


ABALATION_IDS = ["A0", "A1", "A2", "A3", "A4", "A5"]


def load_queries(path: Path) -> list[dict]:
    out: list[dict] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out


def hit_and_rank(relevant: list[str], retrieved: list[dict], k: int) -> tuple[int, int]:
    for i, r in enumerate(retrieved[:k], 1):
        src = (r.get("metadata") or {}).get("source") or ""
        for rel in relevant:
            if rel in src:
                return 1, i
    return 0, 0


def mrr_score(relevant: list[str], retrieved: list[dict], k: int) -> float:
    for i, r in enumerate(retrieved[:k], 1):
        src = (r.get("metadata") or {}).get("source") or ""
        for rel in relevant:
            if rel in src:
                return 1.0 / i
    return 0.0


def _apply_ablation(aid: str) -> dict:
    """把 ablation_overrides[aid] 应用为 runtime overlay，返回给 retrieve 的参数 dict。"""
    override = tuning.TUNING_CONFIG["ablation_overrides"][aid]
    tuning.set_runtime_overlay({"global": override})
    cfg = tuning.get_tuning()["global"]
    return {
        "use_hybrid": cfg.get("bm25_weight", 0.0) > 0.0,
        "use_rerank": cfg.get("use_rerank", False),
        "vector_weight": cfg["vector_weight"],
        "bm25_weight": cfg["bm25_weight"],
        "min_bm25_score": cfg.get("min_bm25_score", 0.0),
        "query_feature_routing": cfg.get("query_feature_routing", False),
        "doc_type_boost_enabled": cfg.get("doc_type_boost_enabled", False),
    }


def evaluate_ablation(aid: str, queries: list[dict], top_k: int) -> dict:
    params = _apply_ablation(aid)
    print(f"\n>>> Ablation {aid}: {params}")

    t0 = time.time()
    by_diff: dict[str, dict] = defaultdict(lambda: {"hit_sum": 0, "mrr_sum": 0.0, "n": 0})
    overall = {"hit_sum": 0, "mrr_sum": 0.0, "n": 0}
    per_query: list[dict] = []

    for q in queries:
        try:
            retrieved = retrieve(query=q["query"], top_k=top_k, **params)
        except Exception as e:
            print(f"  ERR on query '{q['query']}': {type(e).__name__}: {e}")
            retrieved = []
        h, _ = hit_and_rank(q["relevant_sources"], retrieved, top_k)
        m = mrr_score(q["relevant_sources"], retrieved, top_k)
        diff = q.get("difficulty", "unknown")
        by_diff[diff]["n"] += 1
        by_diff[diff]["hit_sum"] += h
        by_diff[diff]["mrr_sum"] += m
        overall["n"] += 1
        overall["hit_sum"] += h
        overall["mrr_sum"] += m
        per_query.append({
            "query": q["query"],
            "difficulty": diff,
            "hit": h,
            "mrr": m,
        })

    elapsed = time.time() - t0

    def _agg(b: dict) -> dict:
        n = b["n"]
        return {
            "queries": n,
            "hit_rate@5": round(b["hit_sum"] / n, 4) if n else 0.0,
            "mrr@5": round(b["mrr_sum"] / n, 4) if n else 0.0,
        }

    return {
        "ablation": aid,
        "params": params,
        "overall": _agg(overall),
        "by_difficulty": {d: _agg(v) for d, v in sorted(by_diff.items())},
        "elapsed_sec": round(elapsed, 2),
        "per_query": per_query,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--ablation", nargs="*", default=None,
                        help="指定要跑的 ablation id（默认跑全部 A0~A5）")
    args = parser.parse_args()

    qpath = PROJECT_ROOT / "data" / "eval" / "test_queries.jsonl"
    queries = load_queries(qpath)
    n_easy = sum(1 for q in queries if q.get("difficulty") == "easy")
    n_med = sum(1 for q in queries if q.get("difficulty") == "medium")
    n_hard = sum(1 for q in queries if q.get("difficulty") == "hard")
    print(f">>> 加载 {len(queries)} 条 query (easy={n_easy} medium={n_med} hard={n_hard})")

    aids = args.ablation or ABALATION_IDS
    results = []
    try:
        for aid in aids:
            try:
                r = evaluate_ablation(aid, queries, args.top_k)
            except Exception as e:
                print(f"  ERR {aid}: {type(e).__name__}: {e}")
                continue
            ov = r["overall"]
            print(f"  overall: hit_rate@{args.top_k}={ov['hit_rate@5']:.3f}  mrr@{args.top_k}={ov['mrr@5']:.3f}  ({r['elapsed_sec']}s)")
            for diff, m in r["by_difficulty"].items():
                print(f"    {diff:<8} n={m['queries']:>2}  hit={m['hit_rate@5']:.3f}  mrr={m['mrr@5']:.3f}")
            results.append(r)
    finally:
        tuning.clear_runtime_overlay()

    if not results:
        return

    print("\n" + "=" * 90)
    print(f"{'Ablation':<10} {'维度':<8} {'N':>4} {'hit_rate@5':>11} {'mrr@5':>8} {'Δhit vs 前一':>14} {'耗时(s)':>8}")
    print("-" * 90)
    prev_hit = None
    for r in results:
        ov = r["overall"]
        delta = ""
        if prev_hit is not None:
            delta = f"{ov['hit_rate@5'] - prev_hit:+.4f}"
        prev_hit = ov["hit_rate@5"]
        print(f"{r['ablation']:<10} {'overall':<8} {ov['queries']:>4} {ov['hit_rate@5']:>11.4f} {ov['mrr@5']:>8.4f} {delta:>14} {r['elapsed_sec']:>8.1f}")
        for diff, m in r["by_difficulty"].items():
            print(f"{'':<10} {diff:<8} {m['queries']:>4} {m['hit_rate@5']:>11.4f} {m['mrr@5']:>8.4f} {'':>14} {'':>8}")
    print("=" * 90)

    out = PROJECT_ROOT / "backend" / "ablation_report.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n详细报告: {out}")


if __name__ == "__main__":
    main()
