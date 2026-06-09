"""Pipeline v2 端到端测试：3 场景（纯知识 / 纯工具 / 混合型）。

用法：
    env -u PYTHONPATH \\
        /home/packages/miniconda3/envs/mineru_env/bin/python \\
        backend/scripts/test_pipeline_v2.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time


def _load_dotenv() -> None:
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

# 让 backend/ 可 import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# 让 skills/ 可 import
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills"))


async def test_knowledge():
    """场景 1：纯知识问答（只走 RAG 检索，不调工具）。"""
    from rag.pipeline_v2 import rag_query_v2

    print("=" * 60)
    print("【场景 1】纯知识问答")
    print("=" * 60)
    query = "什么是 SSR 标记？在构树中有哪些应用？"
    print(f"Query: {query}")

    t0 = time.time()
    result = await rag_query_v2(query=query, top_k=5)
    elapsed = time.time() - t0

    print(f"Intent: {result['intent']} (confidence={result['confidence']:.2f})")
    print(f"Retrieved: {result['retrieved_count']} docs")
    print(f"Rounds: {result.get('rounds_used', '?')}")
    print(f"Answer (前 300 字): {result['answer'][:300]}")
    print(f"Time: {elapsed:.1f}s")
    print(f"Tool results: {result.get('tool_results', [])}")
    assert result["intent"] == "knowledge", f"Expected knowledge, got {result['intent']}"
    assert not result.get("tool_results"), "Knowledge branch should have no tool_results"
    print("✅ 通过\n")


async def test_tool():
    """场景 2：纯工具调用（BLAST 比对）。"""
    from rag.pipeline_v2 import rag_query_v2

    print("=" * 60)
    print("【场景 2】纯工具调用")
    print("=" * 60)
    query = "帮我 BLAST 比对这条序列 ATCGATCGATCGATCGATCGATCG，e-value 设 1e-5"
    print(f"Query: {query}")

    t0 = time.time()
    result = await rag_query_v2(query=query, top_k=5)
    elapsed = time.time() - t0

    print(f"Intent: {result['intent']} (confidence={result['confidence']:.2f})")
    print(f"Tool results: {json.dumps(result.get('tool_results', []), ensure_ascii=False)[:500]}")
    print(f"Plan: {json.dumps(result.get('plan'), ensure_ascii=False)[:300]}")
    print(f"Answer (前 300 字): {result['answer'][:300]}")
    print(f"Time: {elapsed:.1f}s")
    assert result["intent"] in ("tool", "hybrid"), f"Expected tool/hybrid, got {result['intent']}"
    print("✅ 通过\n")


async def test_hybrid():
    """场景 3：混合型（工具 + 知识）。"""
    from rag.pipeline_v2 import rag_query_v2

    print("=" * 60)
    print("【场景 3】混合型（工具 + 知识）")
    print("=" * 60)
    query = "用 BLAST 找出 BpMYB1 基因的同源序列，并解释 MYB 转录因子在植物抗逆中的功能"
    print(f"Query: {query}")

    t0 = time.time()
    result = await rag_query_v2(query=query, top_k=5)
    elapsed = time.time() - t0

    print(f"Intent: {result['intent']} (confidence={result['confidence']:.2f})")
    print(f"Retrieved: {result['retrieved_count']} docs")
    print(f"Tool results: {json.dumps(result.get('tool_results', []), ensure_ascii=False)[:500]}")
    print(f"Plan: {json.dumps(result.get('plan'), ensure_ascii=False)[:300]}")
    print(f"Answer (前 300 字): {result['answer'][:300]}")
    print(f"Time: {elapsed:.1f}s")
    assert result["intent"] in ("hybrid", "tool"), f"Expected hybrid/tool, got {result['intent']}"
    print("✅ 通过\n")


async def main():
    print("Pipeline v2 端到端测试")
    print(f"LLM_MODEL: {os.getenv('LLM_MODEL', '?')}")
    print()

    results = {}
    for name, fn in [
        ("knowledge", test_knowledge),
        ("tool", test_tool),
        ("hybrid", test_hybrid),
    ]:
        try:
            await fn()
            results[name] = "✅"
        except Exception as e:
            print(f"❌ {name} 失败: {type(e).__name__}: {e}\n")
            results[name] = f"❌ {e}"

    print("=" * 60)
    print("【总结】")
    print("=" * 60)
    for k, v in results.items():
        print(f"  {k:15s} {v}")

    return 0 if all(v == "✅" for v in results.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
