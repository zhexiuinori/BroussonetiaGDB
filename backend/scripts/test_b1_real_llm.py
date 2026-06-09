"""B1 真实 LLM 验证 v2：模仿 routes.py 调 LLM 的写法，绕开 httpx 0.28 + openai 1.51 冲突。

策略：显式传 http_client=httpx.Client(proxy=None)，禁用环境变量里的代理检测。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
from openai import OpenAI  # noqa: E402
from rag import chat_store  # noqa: E402
from config import settings  # noqa: E402


SUMMARY_PROMPT = """你是构属植物基因组数据库的对话摘要助手。请将以下历史对话压缩为一段简洁的中文摘要，要求：

1. 保留用户研究的主题/基因/物种/方法
2. 保留关键事实和结论
3. 控制在 200 字以内
4. 不要加入你自己的判断
5. 直接输出摘要文本，不要加"摘要："等前缀

{history}

请输出新摘要："""


def make_llm_client() -> OpenAI:
    """模仿 routes.py 写法，但显式禁用代理避免 httpx 0.28 冲突。"""
    base_url = settings.LLM_API_URL
    for suffix in ("/chat/completions", "/v1/chat/completions"):
        if base_url.endswith(suffix):
            base_url = base_url[: -len(suffix)]
            break
    if not base_url.endswith("/v1"):
        base_url = base_url.rstrip("/") + "/v1"

    return OpenAI(
        api_key=settings.LLM_API_KEY,
        base_url=base_url,
        http_client=httpx.Client(proxy=None, timeout=httpx.Timeout(60.0)),
    )


def llm_summarize(text: str) -> str:
    client = make_llm_client()
    t0 = time.time()
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=[
            {"role": "system", "content": "你是一个对话摘要助手。"},
            {"role": "user", "content": SUMMARY_PROMPT.format(history=text)},
        ],
        temperature=0.2,
        max_tokens=400,
    )
    elapsed = time.time() - t0
    out = (response.choices[0].message.content or "").strip()
    print(f"  [LLM] {settings.LLM_MODEL} 耗时 {elapsed:.2f}s，返回 {len(out)} 字")
    return out


def make_30_turns(sid: str) -> None:
    turns = [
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
    for i, (q, a) in enumerate(turns):
        chat_store.upsert_message(session_id=sid, role="user", content=f"第{i+1}轮：{q}")
        chat_store.upsert_message(session_id=sid, role="assistant", content=a)


def main():
    chat_store.init_db()
    print(f"LLM: {settings.LLM_MODEL}")
    print(f"base_url: {settings.LLM_API_URL}\n")

    sid = chat_store.create_session(title="b1-real-llm-v2")
    print(f"创建 session: {sid}")
    make_30_turns(sid)
    n = chat_store.count_messages(sid)
    print(f"插入 32 条对话: count={n}\n")

    print("触发真实 LLM 摘要...")
    t0 = time.time()
    triggered = chat_store.maybe_summarize(sid, llm_summarize)
    total = time.time() - t0
    print(f"触发结果: {triggered}，总耗时 {total:.2f}s\n")

    summary = chat_store.get_session_summary(sid)
    n_after = chat_store.count_messages(sid)
    print(f"最终 summary ({len(summary) if summary else 0} 字):")
    print("-" * 60)
    print(summary)
    print("-" * 60)
    print(f"剩余消息数: {n_after}（期望 22）\n")

    with chat_store._connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))

    assert triggered, "应触发"
    assert summary and len(summary) > 50, f"摘要过短: {len(summary) if summary else 0}"
    assert n_after == 22, f"期望 22 条，实际 {n_after}"
    print("✓ 真实 LLM 验证通过")


if __name__ == "__main__":
    main()
