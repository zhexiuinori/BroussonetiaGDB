from __future__ import annotations

import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from rag.retriever import retrieve


TEST_QUERIES = [
    "什么是 BLAST？",
    "BLASTN 怎么用？",
    "Broussonetia papyrifera 的耐镉基因有哪些？",
    "paper mulberry cadmium stress",
    "如何做 SSR 标记搜索？",
    "BLASTX 与 BLASTP 区别",
    "GenBank 提交流程",
    "构树的基因组大小是多少？",
]


def truncate(s: str, n: int = 150) -> str:
    return s.replace("\n", " ") if len(s) <= n else s[:n].replace("\n", " ") + f"...[+{len(s)-n}]"


def run_query(query: str, top_k: int = 5) -> dict:
    t0 = time.time()
    hybrid = retrieve(query, top_k=top_k, use_hybrid=True, candidate_k=20)
    hybrid_time = time.time() - t0

    t0 = time.time()
    vector_only = retrieve(query, top_k=top_k, use_hybrid=False, candidate_k=20)
    vector_time = time.time() - t0

    return {
        "query": query,
        "hybrid": {
            "results": [
                {
                    "rank": i + 1,
                    "source": r["metadata"].get("source", "?"),
                    "page": r["metadata"].get("page_num"),
                    "rrf_score": r.get("rrf_score"),
                    "from_vector": r.get("from_vector", False),
                    "from_bm25": r.get("from_bm25", False),
                    "content_preview": truncate(r["content"], 200),
                }
                for i, r in enumerate(hybrid)
            ],
            "elapsed": round(hybrid_time, 3),
        },
        "vector_only": {
            "results": [
                {
                    "rank": i + 1,
                    "source": r["metadata"].get("source", "?"),
                    "page": r["metadata"].get("page_num"),
                    "distance": r.get("distance"),
                    "content_preview": truncate(r["content"], 200),
                }
                for i, r in enumerate(vector_only)
            ],
            "elapsed": round(vector_time, 3),
        },
    }


def main():
    print("=" * 70)
    print("Hybrid 检索 (vector + BM25 + RRF) 验证")
    print("=" * 70)

    out = []
    for q in TEST_QUERIES:
        print(f"\n>>> Q: {q}")
        r = run_query(q, top_k=5)
        out.append(r)

        h = r["hybrid"]
        v = r["vector_only"]
        h_ids = {(x["source"], x["page"]) for x in h["results"]}
        v_ids = {(x["source"], x["page"]) for x in v["results"]}
        overlap = len(h_ids & v_ids)
        only_hybrid = h_ids - v_ids
        only_vector = v_ids - h_ids

        print(f"  hybrid {len(h['results'])}条 ({h['elapsed']}s) | vector {len(v['results'])}条 ({v['elapsed']}s) | overlap={overlap}/5 | hybrid新增={len(only_hybrid)} | vector新增={len(only_vector)}")
        for x in h["results"][:3]:
            tag = []
            if x["from_vector"]:
                tag.append("V")
            if x["from_bm25"]:
                tag.append("B")
            tag_str = "+".join(tag) if tag else "?"
            print(f"    [{x['rank']}] ({tag_str}) RRF={x['rrf_score']:.4f}  {x['source'][:40]:<40}  p.{x['page']}")

    out_path = PROJECT_ROOT / "retrieval_test_report.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print()
    print("=" * 70)
    print(f"详细报告: {out_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
