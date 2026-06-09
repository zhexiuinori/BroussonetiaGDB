"""B1 Map 策略验证：拆 4 段 × 4 轮 × 独立 LLM 摘要 × 程序拼接。

预期：覆盖 16/16 轮。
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

MAP_PROMPT = """你是构属植物基因组数据库的对话摘要助手。请将以下对话压缩为一段简洁的中文摘要。

要求：
1. 保留所有轮次的关键主题/基因/物种/工具/方法/数字/事实
2. 控制在 200-300 字
3. 用流畅段落输出
4. 直接输出摘要，不要"摘要："等前缀

对话：
__TEXT__

请输出摘要："""


def map_summarize(text: str) -> str:
    client = get_llm_client()
    t0 = time.time()
    prompt = MAP_PROMPT.replace("__TEXT__", text)
    resp = client.chat.completions.create(
        model=TEST_MODEL,
        messages=[
            {"role": "system", "content": "你是对话摘要助手。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=800,
    )
    out = (resp.choices[0].message.content or "").strip()
    print(f"  [Map] 耗时 {time.time()-t0:.2f}s，输出 {len(out)} 字")
    return out


TURNS = [
    ("什么是 BLAST？", "BLAST 是 Basic Local Alignment Search Tool 的缩写，用于在核酸或蛋白序列数据库中搜索与查询序列相似的区域。"),
    ("BLASTX 与 BLASTP 有什么区别？", "BLASTX 将核酸翻译成蛋白比对蛋白库；BLASTP 直接比对蛋白序列。BLASTX 适合未知功能的核酸序列。"),
    ("e-value 阈值推荐多少？", "一般 1e-5 是较严格的阈值，1e-3 用于初步筛选，1e-1 用于远程同源检测。"),
    ("Broussonetia papyrifera 基因组大小？", "B. papyrifera 基因组约 387 Mb，染色体数 2n=26。"),
    ("如何做 SSR 标记开发？", "用 MISA 工具扫描基因组 1-6 bp 重复基元，保留 ≥5 次重复的位点。"),
    ("转录组 FPKM 怎么计算？", "FPKM = (reads × 10^9) / (gene_length × total_reads)，考虑了基因长度和测序深度。"),
    ("MYB 转录因子家族有什么功能？", "MYB 家族参与次生代谢、细胞分化、应激响应。Broussonetia 中已鉴定 100+ 成员。"),
    ("染色体级别组装怎么做？", "通常用 Hi-C 数据辅助挂载，配合 Bionano 光学图谱和 10x Genomics Linked Reads。"),
    ("Hi-C 挂载原理？", "Hi-C 捕获空间邻近的染色质互作，通过互作频率推断 contig 在染色体上的位置。"),
    ("基因家族扩张收缩分析用什么工具？", "常用 CAFE5，基于 birth-death 模型检测每个家族在物种分化前后的成员数变化。"),
    ("Ka/Ks 怎么解读？", "Ka/Ks > 1 表示正选择，=1 表示中性进化，<1 表示纯化选择。"),
    ("如何评估基因组组装质量？", "用 BUSCO 评估完整性，LAI 评估连续性，Merqury 评估碱基准确性。"),
    ("什么是 LAI？", "LAI = LTR Assembly Index，评估基因组中 LTR-RTs 的连续性，>20 达到参考级。"),
    ("如何做基因功能注释？", "整合 InterProScan 结构域、Blast2GO GO、KEGG pathway、Swiss-Prot 同源比对。"),
    ("orthofinder 怎么用？", "OrthoFinder 用 DIAMOND/MMseqs2 做全基因组比对，自动识别直系同源群和物种树。"),
    ("如何画 Circos 基因组圈图？", "用 Circos 或 shinyCircos，前者用 conf 配置文件，后者是 R shiny 包。"),
]


KEYWORDS = [
    ["BLAST"],
    ["BLASTX", "BLASTP"],
    ["e-value"],
    ["387", "Mb", "2n=26"],
    ["SSR", "MISA"],
    ["FPKM"],
    ["MYB"],
    ["Hi-C", "Bionano"],
    ["Hi-C"],
    ["CAFE5"],
    ["Ka/Ks"],
    ["BUSCO"],
    ["LAI", "LTR"],
    ["InterProScan", "Blast2GO", "KEGG"],
    ["OrthoFinder", "DIAMOND"],
    ["Circos", "shinyCircos"],
]


def check_coverage(summary: str):
    missed = []
    hit = 0
    for i, kws in enumerate(KEYWORDS):
        if any(k in summary for k in kws):
            hit += 1
        else:
            missed.append(f"  缺失第 {i+1} 轮（关键词 {kws}）")
    return hit, len(KEYWORDS), missed


def main():
    chat_store.init_db()
    print(f"LLM: {TEST_MODEL}\n")

    sid = chat_store.create_session(title="b1-map")
    print(f"创建 session: {sid}")
    for i, (q, a) in enumerate(TURNS):
        chat_store.upsert_message(session_id=sid, role="user", content=f"第{i+1}轮：{q}")
        chat_store.upsert_message(session_id=sid, role="assistant", content=a)
    n = chat_store.count_messages(sid)
    print(f"插入 32 条对话: count={n}")

    # 预览切分
    chunks = chat_store.build_chunked_texts(sid, chunk_turns=4)
    print(f"Map 拆段: {len(chunks)} 段 × {chat_store.CHUNK_TURNS} 轮")
    for i, c in enumerate(chunks):
        print(f"  段 {i+1}: {len(c)} 字")

    print("\n触发 Map 摘要...")
    t0 = time.time()
    triggered = chat_store.maybe_summarize_map(sid, map_summarize)
    total = time.time() - t0
    print(f"触发结果: {triggered}，总耗时 {total:.2f}s\n")

    summary = chat_store.get_session_summary(sid)
    n_after = chat_store.count_messages(sid)
    print(f"最终 summary ({len(summary) if summary else 0} 字):")
    print("-" * 60)
    print(summary)
    print("-" * 60)
    print(f"剩余消息数: {n_after}\n")

    hit, total_kw, missed = check_coverage(summary or "")
    print(f"覆盖度: {hit}/{total_kw} 轮")
    if missed:
        print("缺失:")
        for m in missed:
            print(m)
    print()

    with chat_store._connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))

    assert triggered, "应触发"
    expected = n - chat_store.MAX_KEEP  # 32 - 20 = 12
    assert n_after == expected, f"期望 {expected} 条，实际 {n_after}"
    print(f"✓ Map 策略验证通过（覆盖 {hit}/{total_kw} = {hit*100//total_kw}%）")


if __name__ == "__main__":
    main()
