"""B1 Extract 策略验证：程序提取关键句 + 1 次 LLM 润色。

预期：1 次 LLM 调用，覆盖 14-16/16 轮。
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

POLISH_PROMPT = """你是构属植物基因组数据库的对话摘要助手。

【任务】
下面是从一段对话中提取的 Q&A 关键句。请改写为一段简洁、流畅的中文摘要。

【要求】
1. 保留所有轮次的：用户研究主题、关键事实、工具/物种/数字
2. 控制在 400-700 字
3. 用流畅段落输出，不要列表/编号
4. 不要"摘要："等前缀
5. 如果有【历史摘要】，必须保留其中的事实

【输入】
__INPUT__

【输出】
"""


def llm_polish(text: str) -> str:
    client = get_llm_client()
    t0 = time.time()
    prompt = POLISH_PROMPT.replace("__INPUT__", text)
    resp = client.chat.completions.create(
        model=TEST_MODEL,
        messages=[
            {"role": "system", "content": "你是摘要润色助手。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=1500,
    )
    out = (resp.choices[0].message.content or "").strip()
    print(f"  [Polish] 耗时 {time.time()-t0:.2f}s，输入 {len(text)} 字，输出 {len(out)} 字 (finish={resp.choices[0].finish_reason})")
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

    sid = chat_store.create_session(title="b1-extract")
    print(f"创建 session: {sid}")
    for i, (q, a) in enumerate(TURNS):
        chat_store.upsert_message(session_id=sid, role="user", content=f"第{i+1}轮：{q}")
        chat_store.upsert_message(session_id=sid, role="assistant", content=a)
    n = chat_store.count_messages(sid)
    print(f"插入 32 条对话: count={n}")

    # 预览提取
    extract = chat_store.extract_key_lines(sid)
    print(f"程序提取关键句: {len(extract) if extract else 0} 字\n")
    print("--- 提取预览（前 800 字）---")
    print(extract[:800])
    print("---\n")

    print("触发 Extract 摘要...")
    t0 = time.time()
    triggered = chat_store.maybe_summarize_extract(sid, llm_polish)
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
    expected = n - chat_store.MAX_KEEP
    assert n_after == expected, f"期望 {expected} 条，实际 {n_after}"
    print(f"✓ Extract 策略验证通过（覆盖 {hit}/{total_kw} = {hit*100//total_kw}%）")


if __name__ == "__main__":
    main()
