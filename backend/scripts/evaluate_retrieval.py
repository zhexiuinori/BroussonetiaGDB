from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from rag.retriever import retrieve


def load_queries(path: Path) -> list[dict]:
    out: list[dict] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out


def hit_and_rank(relevant: list[str], retrieved: list[dict], k: int, source_match: str = "contains") -> tuple[int, int]:
    for i, r in enumerate(retrieved[:k], 1):
        src = r["metadata"].get("source") or ""
        for rel in relevant:
            if source_match == "contains" and rel in src:
                return 1, i
            if source_match == "exact" and rel == src:
                return 1, i
    return 0, 0


def mrr_score(relevant: list[str], retrieved: list[dict], k: int, source_match: str = "contains") -> float:
    for i, r in enumerate(retrieved[:k], 1):
        src = r["metadata"].get("source") or ""
        for rel in relevant:
            if source_match == "contains" and rel in src:
                return 1.0 / i
            if source_match == "exact" and rel == src:
                return 1.0 / i
    return 0.0


def keyword_hit_ratio(relevant_keywords: list[str], retrieved: list[dict], k: int) -> float:
    if not relevant_keywords:
        return None
    text = " ".join((r.get("content") or "") for r in retrieved[:k])
    hit = sum(1 for kw in relevant_keywords if kw.lower() in text.lower())
    return hit / len(relevant_keywords)


def evaluate_mode(name: str, queries: list[dict], top_k: int, use_hybrid: bool, use_rerank: bool) -> dict:
    t0 = time.time()
    per_query: list[dict] = []
    by_diff: dict[str, dict] = defaultdict(lambda: {"hit_sum": 0, "mrr_sum": 0.0, "kw_sum": 0.0, "kw_n": 0, "n": 0})
    overall = {"hit_sum": 0, "mrr_sum": 0.0, "kw_sum": 0.0, "kw_n": 0, "n": 0}

    for q in queries:
        retrieved = retrieve(
            query=q["query"],
            top_k=top_k,
            use_hybrid=use_hybrid,
            use_rerank=use_rerank,
            candidate_k=20,
        )
        h, rank = hit_and_rank(q["relevant_sources"], retrieved, top_k)
        m = mrr_score(q["relevant_sources"], retrieved, top_k)
        kw = keyword_hit_ratio(q.get("expected_keywords", []), retrieved, top_k)

        diff = q.get("difficulty", "unknown")
        bucket = by_diff[diff]
        bucket["n"] += 1
        bucket["hit_sum"] += h
        bucket["mrr_sum"] += m
        if kw is not None:
            bucket["kw_sum"] += kw
            bucket["kw_n"] += 1

        overall["n"] += 1
        overall["hit_sum"] += h
        overall["mrr_sum"] += m
        if kw is not None:
            overall["kw_sum"] += kw
            overall["kw_n"] += 1

        per_query.append(
            {
                "query": q["query"],
                "difficulty": diff,
                "relevant": q["relevant_sources"],
                "expected_keywords": q.get("expected_keywords", []),
                "top_sources": [r["metadata"].get("source") for r in retrieved[: top_k]],
                "hit": h,
                "mrr": m,
                "kw_ratio": kw,
            }
        )

    elapsed = time.time() - t0

    def _agg(b: dict) -> dict:
        n = b["n"]
        return {
            "queries": n,
            "hit_rate@k": round(b["hit_sum"] / n, 4) if n else 0.0,
            "mrr@k": round(b["mrr_sum"] / n, 4) if n else 0.0,
            "kw_hit_ratio": round(b["kw_sum"] / b["kw_n"], 4) if b["kw_n"] else None,
        }

    by_diff_agg = {d: _agg(v) for d, v in sorted(by_diff.items())}
    return {
        "name": name,
        "top_k": top_k,
        "use_hybrid": use_hybrid,
        "use_rerank": use_rerank,
        "overall": _agg(overall),
        "by_difficulty": by_diff_agg,
        "elapsed_sec": round(elapsed, 2),
        "per_query": per_query,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--weights", nargs=2, type=float, default=None,
                        metavar=("VEC_W", "BM25_W"),
                        help="调整 hybrid 模式的 vector/bm25 权重")
    args = parser.parse_args()

    qpath = PROJECT_ROOT / "data" / "eval" / "test_queries.jsonl"
    queries = load_queries(qpath)
    n_easy = sum(1 for q in queries if q.get("difficulty") == "easy")
    n_med = sum(1 for q in queries if q.get("difficulty") == "medium")
    n_hard = sum(1 for q in queries if q.get("difficulty") == "hard")
    print(f">>> 加载 {len(queries)} 条 query (easy={n_easy} medium={n_med} hard={n_hard})")

    if args.weights:
        vw, bw = args.weights
        from rag import retriever
        retriever.vector_weight_default = vw
        retriever.bm25_weight_default = bw
        print(f">>> 自定义 RRF 权重: vector={vw} bm25={bw}")

    modes = [
        ("vector",     dict(use_hybrid=False, use_rerank=False)),
        ("hybrid",     dict(use_hybrid=True,  use_rerank=False)),
        ("hybrid+rerank", dict(use_hybrid=True, use_rerank=True)),
    ]

    results = []
    for name, kw in modes:
        print(f"\n>>> 模式: {name}")
        try:
            r = evaluate_mode(name, queries, args.top_k, **kw)
        except Exception as e:
            print(f"  ERR: {type(e).__name__}: {e}")
            continue
        ov = r["overall"]
        print(f"  overall:  hit_rate@{args.top_k}={ov['hit_rate@k']:.3f}  mrr@{args.top_k}={ov['mrr@k']:.3f}")
        for diff, m in r["by_difficulty"].items():
            print(f"    {diff:<8} n={m['queries']:>2}  hit={m['hit_rate@k']:.3f}  mrr={m['mrr@k']:.3f}")
        print(f"  ({r['elapsed_sec']}s)")
        results.append(r)

    if not results:
        return

    print("\n" + "=" * 78)
    print(f"{'模式':<18} {'维度':<8} {'N':>4} {'hit_rate@5':>11} {'mrr@5':>8} {'kw_hit':>8}")
    print("-" * 78)
    for r in results:
        print(f"{r['name']:<18} {'overall':<8} {r['overall']['queries']:>4} {r['overall']['hit_rate@k']:>11.3f} {r['overall']['mrr@k']:>8.3f} {(r['overall']['kw_hit_ratio'] or 0):>8.3f}")
        for diff, m in r["by_difficulty"].items():
            print(f"{'':<18} {diff:<8} {m['queries']:>4} {m['hit_rate@k']:>11.3f} {m['mrr@k']:>8.3f} {(m['kw_hit_ratio'] or 0):>8.3f}")
    print("=" * 78)

    out = PROJECT_ROOT / "backend" / "eval_report.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n详细报告: {out}")


if __name__ == "__main__":
    main()
