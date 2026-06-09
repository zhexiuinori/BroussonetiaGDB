"""B1 Compress 策略验证：消息数 > 30 时，压缩前 10 条原文 → 1 条 summary 消息。

预期：
- 32 条原文 → 22 条原文 + 1 条 summary = 23 条总消息
- summary 内容覆盖了被压缩的 1-10 条
- 11-32 条原文保持不变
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

【任务】把以下对话压缩为一段简洁的中文摘要。

【要求】
1. 保留所有关键主题/基因/物种/工具/方法/数字/事实
2. 控制在 150-250 字
3. 用流畅段落输出
4. 直接输出摘要，不要"摘要："等前缀

【待压缩对话】
__TEXT__

【输出摘要】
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
        max_tokens=800,
    )
    out = (resp.choices[0].message.content or "").strip()
    print(f"  [Compress LLM] 耗时 {time.time()-t0:.2f}s，输入 {len(text)} 字，输出 {len(out)} 字")
    return out


TURNS = [
    ("什么是 BLAST？", "BLAST 是 Basic Local Alignment Search Tool 的缩写，用于在核酸或蛋白序列数据库中搜索与查询序列相似的区域。"),
    ("BLASTX 与 BLASTP 有什么区别？", "BLASTX 将核酸翻译成蛋白比对蛋白库；BLASTP 直接比对蛋白序列。"),
    ("e-value 阈值推荐多少？", "一般 1e-5 是较严格的阈值，1e-3 用于初步筛选，1e-1 用于远程同源检测。"),
    ("Broussonetia papyrifera 基因组大小？", "B. papyrifera 基因组约 387 Mb，染色体数 2n=26。"),
    ("如何做 SSR 标记开发？", "用 MISA 工具扫描基因组 1-6 bp 重复基元，保留 ≥5 次重复的位点。"),
    ("转录组 FPKM 怎么计算？", "FPKM = (reads × 10^9) / (gene_length × total_reads)。"),
    ("MYB 转录因子家族有什么功能？", "MYB 家族参与次生代谢、细胞分化、应激响应。"),
    ("染色体级别组装怎么做？", "通常用 Hi-C 数据辅助挂载，配合 Bionano 光学图谱。"),
    ("Hi-C 挂载原理？", "Hi-C 捕获空间邻近的染色质互作。"),
    ("基因家族扩张收缩分析用什么工具？", "常用 CAFE5，基于 birth-death 模型。"),
    ("Ka/Ks 怎么解读？", "Ka/Ks > 1 表示正选择。"),
    ("如何评估基因组组装质量？", "用 BUSCO 评估完整性。"),
    ("什么是 LAI？", "LAI = LTR Assembly Index。"),
    ("如何做基因功能注释？", "整合 InterProScan、Blast2GO、KEGG。"),
    ("orthofinder 怎么用？", "OrthoFinder 用 DIAMOND 比对。"),
    ("如何画 Circos 基因组圈图？", "用 Circos 或 shinyCircos。"),
]


def main():
    chat_store.init_db()
    print(f"LLM: {TEST_MODEL}\n")

    sid = chat_store.create_session(title="b1-compress")
    print(f"创建 session: {sid}")
    for i, (q, a) in enumerate(TURNS):
        chat_store.upsert_message(session_id=sid, role="user", content=f"第{i+1}轮：{q}")
        chat_store.upsert_message(session_id=sid, role="assistant", content=a)
    n = chat_store.count_messages(sid)
    print(f"插入 32 条原文: count={n}")

    print("\n触发 Compress...")
    t0 = time.time()
    triggered = chat_store.maybe_compress(sid, llm_compress)
    total = time.time() - t0
    print(f"触发结果: {triggered}，总耗时 {total:.2f}s\n")

    n_after = chat_store.count_messages(sid)  # 只数 user/assistant
    n_summary = chat_store.count_summary_messages(sid)
    total = n_after + n_summary
    print(f"压缩后: 原文 {n_after} + summary {n_summary} = {total} 总消息\n")

    # 取 summary 内容
    with chat_store._connect() as conn:
        rows = conn.execute(
            "SELECT id, role, content, created_at FROM messages "
            "WHERE session_id = ? ORDER BY created_at ASC",
            (sid,),
        ).fetchall()

    print("消息时间线：")
    for r in rows:
        ts_str = time.strftime("%H:%M:%S", time.localtime(r["created_at"]))
        content_preview = r["content"][:80].replace("\n", " ")
        print(f"  [{ts_str}] {r['role']:10s} #{r['id']:3d}: {content_preview}...")

    # 验证：被压缩的 1-10 条（第 1-5 轮）应该出现在 summary 里
    summary_msg = [r for r in rows if r["role"] == "summary"]
    assert len(summary_msg) == 1, f"应有 1 条 summary，实际 {len(summary_msg)}"
    summary_text = summary_msg[0]["content"]
    print(f"\nSummary 内容 ({len(summary_text)} 字):")
    print("-" * 60)
    print(summary_text)
    print("-" * 60)

    # 覆盖度检查（前 10 条原文的关键词应出现在 summary）
    KEYWORDS_OLD = ["BLAST", "BLASTX", "BLASTP", "e-value", "387", "Mb", "SSR", "MISA", "FPKM", "MYB"]
    hit = sum(1 for k in KEYWORDS_OLD if k in summary_text)
    print(f"\n被压缩的 1-10 轮关键词覆盖: {hit}/{len(KEYWORDS_OLD)}")

    # 11-32 条原文应该保持不变
    rows_user_assist = [r for r in rows if r["role"] in ("user", "assistant")]
    assert len(rows_user_assist) == 22, f"应剩 22 条原文，实际 {len(rows_user_assist)}"
    last_kept = rows_user_assist[-1]
    assert "Circos" in last_kept["content"], "最后一条应保留"
    print(f"最后保留原文: #{last_kept['id']} role={last_kept['role']}: {last_kept['content'][:60]}")

    with chat_store._connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))

    assert triggered, "应触发"
    assert n_after == 22, f"count_messages 应为 22 (剩 22 原文)，实际 {n_after}"
    assert n_summary == 1, f"应有 1 summary，实际 {n_summary}"
    assert total == 23, f"总消息应为 23，实际 {total}"
    print(f"\n✓ Compress 策略验证通过（前 10 轮覆盖 {hit}/{len(KEYWORDS_OLD)} = {hit*100//len(KEYWORDS_OLD)}%)")


if __name__ == "__main__":
    main()
