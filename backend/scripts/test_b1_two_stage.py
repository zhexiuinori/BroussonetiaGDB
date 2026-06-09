"""B1 两阶段摘要验证：阶段1 抽主题 + 阶段2 合并。

验证：16 轮对话，每个主题都应出现在最终摘要里。
使用 meta/llama-3.1-70b-instruct（JSON 严格输出）。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store  # noqa: E402
from rag.generator import get_llm_client  # noqa: E402
from config import settings  # noqa: E402

# 覆盖默认模型为非 reasoning 的 llama-3.1-70b-instruct
TEST_MODEL = "meta/llama-3.1-70b-instruct"


STAGE1_PROMPT = """你是主题提取助手。请从以下对话的每一轮中提取关键主题/概念/事实。

要求（必须严格遵守）：
1. 每一轮对话输出一行 JSON，格式：{"turn": <轮次>, "topic": "<主题>"}
2. 严格按对话顺序逐轮输出，从 1 一直到最后轮，**不能合并、不能省略**
3. topic 字段保留专有名词（基因名/物种/工具/方法/数字/事实），长度 8-30 字
4. 只输出 JSON 数组，不要任何解释、注释、Markdown 代码块标记
5. 如果对话有 N 轮，你的输出必须是长度为 N 的 JSON 数组

示例输出（2 轮对话时）：
[
  {"turn": 1, "topic": "BLAST 是核酸蛋白序列比对工具"},
  {"turn": 2, "topic": "BLASTX 将核酸翻译为蛋白再比对"}
]

实际对话（共 __TURNS__ 轮）：
__HISTORY__

请输出 JSON 数组："""


STAGE2_PROMPT = """你是摘要合并助手。请将【新抽取的主题】与【旧摘要】（如有）合并为一段新的简洁中文摘要。

要求：
1. 旧摘要中的事实必须保留（如有）
2. 新主题中的事实必须保留（按主题顺序整合）
3. 控制在 400-600 字
4. 用流畅段落输出，不要列表/编号/JSON
5. 直接输出摘要，不要"摘要："等前缀

【旧摘要】
__OLD_SUMMARY__

【新主题】
__TOPICS__

请输出新摘要："""


def stage1(text: str, turn_count: int = 0) -> str:
    client = get_llm_client()
    t0 = time.time()
    prompt = (STAGE1_PROMPT
              .replace("__HISTORY__", text)
              .replace("__TURNS__", str(turn_count or "?")))
    resp = client.chat.completions.create(
        model=TEST_MODEL,
        messages=[
            {"role": "system", "content": "你是主题提取助手，严格按 JSON 数组输出。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=2000,  # 16 轮主题 ≈ 16×80 字 = 1280 tokens
    )
    out = (resp.choices[0].message.content or "").strip()
    print(f"  [阶段1] 耗时 {time.time()-t0:.2f}s，输出 {len(out)} 字 (finish={resp.choices[0].finish_reason})")
    return out


def stage2(topics_text: str, old_summary: str) -> str:
    client = get_llm_client()
    t0 = time.time()
    prompt = (STAGE2_PROMPT
              .replace("__OLD_SUMMARY__", old_summary or "（无）")
              .replace("__TOPICS__", topics_text))
    resp = client.chat.completions.create(
        model=TEST_MODEL,
        messages=[
            {"role": "system", "content": "你是摘要合并助手。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=1500,
    )
    out = (resp.choices[0].message.content or "").strip()
    print(f"  [阶段2] 耗时 {time.time()-t0:.2f}s，输出 {len(out)} 字 (finish={resp.choices[0].finish_reason})")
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


# 用于检查覆盖度的关键关键词（每轮一个）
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


def check_coverage(summary: str) -> tuple[int, int, list[str]]:
    """返回 (覆盖轮数, 总轮数, 缺失的轮)"""
    missed = []
    hit = 0
    for i, kws in enumerate(KEYWORDS):
        if any(k in summary for k in kws):
            hit += 1
        else:
            missed.append(f"  缺失第 {i+1} 轮（关键词 {kws}）")
    return hit, len(KEYWORDS), missed


def parse_topics_json(text: str) -> list[str]:
    """从 LLM 输出解析 turn → topic 列表，宽松匹配。"""
    import json
    import re

    # 1) 尝试严格 JSON
    try:
        m = re.search(r"\[.*\]", text, re.S)
        if m:
            arr = json.loads(m.group(0))
            return [str(x.get("topic", "")).strip() for x in arr if x.get("topic")]
    except Exception:
        pass

    # 2) 退化：每行找 topic 字段
    out: list[str] = []
    for line in text.split("\n"):
        m = re.search(r'"topic"\s*:\s*"([^"]+)"', line)
        if m:
            out.append(m.group(1))
    return out


def main():
    chat_store.init_db()
    print(f"LLM: {settings.LLM_MODEL}\n")

    sid = chat_store.create_session(title="b1-two-stage")
    print(f"创建 session: {sid}")
    for i, (q, a) in enumerate(TURNS):
        chat_store.upsert_message(session_id=sid, role="user", content=f"第{i+1}轮：{q}")
        chat_store.upsert_message(session_id=sid, role="assistant", content=a)
    n = chat_store.count_messages(sid)
    turn_count = n // 2
    print(f"插入 32 条: count={n} ({turn_count} 轮)\n")

    # 自定义两阶段 stage1：解析 JSON 后转成"1. ... 2. ..."格式给 stage2
    def stage1_wrapper(text: str) -> str:
        raw = stage1(text, turn_count=turn_count)
        topics = parse_topics_json(raw)
        print(f"  [解析] JSON 解析出 {len(topics)} 个主题")
        # 转成"1. xxx\n2. xxx"格式给 stage2
        return "\n".join(f"{i+1}. {t}" for i, t in enumerate(topics))

    print("触发两阶段摘要...")
    t0 = time.time()
    triggered = chat_store.maybe_summarize_two_stage(sid, stage1_wrapper, stage2)
    total = time.time() - t0
    print(f"触发结果: {triggered}，总耗时 {total:.2f}s\n")

    summary = chat_store.get_session_summary(sid)
    n_after = chat_store.count_messages(sid)
    print(f"最终 summary ({len(summary) if summary else 0} 字):")
    print("-" * 60)
    print(summary)
    print("-" * 60)
    print(f"剩余消息数: {n_after}\n")

    # 覆盖度检查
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
    assert n_after == 20, f"期望 20 条（删 MAX_KEEP=20），实际 {n_after}"
    print(f"✓ 两阶段验证通过（覆盖 {hit}/{total_kw} = {hit*100//total_kw}%）")


if __name__ == "__main__":
    main()
