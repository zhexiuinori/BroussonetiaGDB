"""B1 合并重压验证：多次触发时，summary 始终只有 1 条。

触发 1：30 条原文 → 22 原文 + 1 summary
触发 2：再加 12 条 → 22+12=34 原文 + 1 summary = 35 > 30 → 触发
        此时：合并 1 旧 summary + 前 10 原文 → 1 新 summary
        结果：22 原文（11-32 轮?需要校验）+ 1 新 summary
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store  # noqa: E402
from rag.generator import get_llm_client  # noqa: E402
from config import settings  # noqa: E402

TEST_MODEL = "meta/llama-3.1-70b-instruct"

COMPRESS_PROMPT = """你是构属植物基因组数据库的对话摘要助手。

【任务】把以下【历史摘要】和【本次新增对话】合并压缩为一段简洁的中文摘要。

【要求】
1. 保留所有关键主题/基因/物种/工具/方法/数字/事实
2. 控制在 300-500 字
3. 用流畅段落输出
4. 直接输出摘要，不要"摘要："等前缀

__TEXT__

【输出新摘要】
"""


def llm_compress(text: str) -> str:
    client = get_llm_client()
    t0 = time.time()
    prompt = COMPRESS_PROMPT.replace("__TEXT__", text)
    resp = client.chat.completions.create(
        model=TEST_MODEL,
        messages=[
            {"role": "system", "content": "你是对话压缩助手。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=1200,
    )
    out = (resp.choices[0].message.content or "").strip()
    print(f"  [Compress LLM] 耗时 {time.time()-t0:.2f}s，输入 {len(text)} 字，输出 {len(out)} 字")
    return out


def make_turns(sid: str, start: int, count: int) -> None:
    topics = [
        ("BLAST 原理", "BLAST 用于核酸蛋白序列比对"),
        ("e-value 阈值", "1e-5 较严格"),
        ("Broussonetia 基因组", "约 387 Mb"),
        ("SSR 标记", "MISA 工具开发"),
        ("FPKM 计算", "FPKM = reads × 10^9 / (gene_length × total_reads)"),
        ("MYB 家族", "参与次生代谢"),
        ("Hi-C 挂载", "用空间邻近互作"),
        ("CAFE5", "基因家族扩张收缩"),
        ("Ka/Ks", ">1 正选择"),
        ("BUSCO 评估", "基因组完整性"),
        ("LAI 指数", "LTR Assembly Index"),
        ("Circos 圈图", "基因组可视化"),
    ]
    for i in range(start, start + count):
        t = topics[i % len(topics)]
        chat_store.upsert_message(sid, "user", f"第{i+1}轮：{t[0]}相关问题？")
        chat_store.upsert_message(sid, "assistant", f"第{i+1}轮：{t[0]} 答案：{t[1]}")
        time.sleep(0.001)


def main():
    chat_store.init_db()
    print(f"LLM: {TEST_MODEL}\n")

    sid = chat_store.create_session(title="b1-merge-compress")
    print(f"创建 session: {sid}")

    # ─── 第 1 阶段：插入 16 轮 = 32 条原文 ───
    make_turns(sid, 0, 16)
    n1 = chat_store.count_messages(sid)
    print(f"\n[阶段1] 插入 32 条: count={n1}")

    print("\n[阶段1] 触发首次 Compress...")
    t0 = time.time()
    triggered1 = chat_store.maybe_compress(sid, llm_compress)
    print(f"  触发: {triggered1}，耗时 {time.time()-t0:.1f}s")

    n1_after = chat_store.count_messages(sid)
    n1_sum = chat_store.count_summary_messages(sid)
    print(f"  压缩后: 原文 {n1_after} + summary {n1_sum} = {n1_after + n1_sum} 总消息")

    summary1 = chat_store.get_summary_text(sid) if hasattr(chat_store, "get_summary_text") else None
    if not summary1:
        with chat_store._connect() as conn:
            row = conn.execute(
                "SELECT content FROM messages WHERE session_id = ? AND role = 'summary'",
                (sid,),
            ).fetchone()
            summary1 = row["content"] if row else None
    print(f"  摘要1 (前 100 字): {summary1[:100] if summary1 else None}...")

    # ─── 第 2 阶段：再插入 6 轮 = 12 条原文，让总数 > 30 触发 ───
    print(f"\n[阶段2] 再插入 12 条...")
    make_turns(sid, 16, 6)
    n2 = chat_store.count_messages(sid)
    print(f"  当前: {n2} 原文 + 1 summary = {n2 + 1}")

    print("\n[阶段2] 触发第 2 次 Compress（合并重压）...")
    t0 = time.time()
    triggered2 = chat_store.maybe_compress(sid, llm_compress)
    print(f"  触发: {triggered2}，耗时 {time.time()-t0:.1f}s")

    n2_after = chat_store.count_messages(sid)
    n2_sum = chat_store.count_summary_messages(sid)
    print(f"  压缩后: 原文 {n2_after} + summary {n2_sum} = {n2_after + n2_sum} 总消息")

    with chat_store._connect() as conn:
        row = conn.execute(
            "SELECT content FROM messages WHERE session_id = ? AND role = 'summary'",
            (sid,),
        ).fetchone()
        summary2 = row["content"] if row else None
    print(f"  摘要2 (前 100 字): {summary2[:100] if summary2 else None}...")

    # ─── 验证 ───
    assert triggered1 and triggered2, "两次都应触发"
    assert n1_sum == 1, f"阶段1 后应有 1 summary，实际 {n1_sum}"
    assert n2_sum == 1, f"阶段2 后应仍只有 1 summary（合并重压），实际 {n2_sum}"
    print(f"\n✓ 合并重压验证通过：始终保持 1 个 summary 消息")

    with chat_store._connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))


if __name__ == "__main__":
    main()
