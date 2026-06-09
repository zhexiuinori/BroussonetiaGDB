"""调试两阶段：直接看 stage1 输出。"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store
from rag.generator import get_llm_client
from config import settings

TEST_MODEL = "meta/llama-3.1-70b-instruct"

STAGE1_PROMPT = """你是主题提取助手。请从以下对话的每一轮中提取关键主题/概念/事实。

要求（必须严格遵守）：
1. 每一轮对话输出一行 JSON，格式：`{"turn": <轮次>, "topic": "<主题>"}`
2. 严格按对话顺序逐轮输出，从 1 一直到最后轮，**不能合并、不能省略**
3. topic 字段保留专有名词（基因名/物种/工具/方法/数字/事实），长度 8-30 字
4. 只输出 JSON 数组，不要任何解释、注释、Markdown 代码块标记
5. 如果对话有 N 轮，你的输出必须是长度为 N 的 JSON 数组

示例（2 轮对话）：
[{"turn": 1, "topic": "BLAST 是核酸蛋白序列比对工具"}, {"turn": 2, "topic": "BLASTX 将核酸翻译为蛋白再比对"}]

实际对话（共 {turn_count} 轮）：
{history}

请输出 JSON 数组："""


# 用真实 16 轮对话
TURNS = [
    ("什么是 BLAST？", "BLAST 是 Basic Local Alignment Search Tool 的缩写"),
    ("BLASTX 与 BLASTP 有什么区别？", "BLASTX 将核酸翻译成蛋白比对蛋白库"),
    ("e-value 阈值推荐多少？", "一般 1e-5 是较严格的阈值"),
    ("Broussonetia papyrifera 基因组大小？", "B. papyrifera 基因组约 387 Mb"),
    ("如何做 SSR 标记开发？", "用 MISA 工具扫描基因组 1-6 bp 重复基元"),
    ("转录组 FPKM 怎么计算？", "FPKM = (reads × 10^9) / (gene_length × total_reads)"),
    ("MYB 转录因子家族有什么功能？", "MYB 家族参与次生代谢、细胞分化、应激响应"),
    ("染色体级别组装怎么做？", "通常用 Hi-C 数据辅助挂载"),
    ("Hi-C 挂载原理？", "Hi-C 捕获空间邻近的染色质互作"),
    ("基因家族扩张收缩分析用什么工具？", "常用 CAFE5"),
    ("Ka/Ks 怎么解读？", "Ka/Ks > 1 表示正选择"),
    ("如何评估基因组组装质量？", "用 BUSCO 评估完整性"),
    ("什么是 LAI？", "LAI = LTR Assembly Index"),
    ("如何做基因功能注释？", "整合 InterProScan 结构域、Blast2GO GO、KEGG pathway"),
    ("orthofinder 怎么用？", "OrthoFinder 用 DIAMOND/MMseqs2 做全基因组比对"),
    ("如何画 Circos 基因组圈图？", "用 Circos 或 shinyCircos"),
]

# 构造拼接文本
parts = ["【最近对话】"]
for i, (q, a) in enumerate(TURNS):
    parts.append(f"用户：第{i+1}轮：{q}")
    parts.append(f"助手：{a}")
text = "\n".join(parts)
print(f"输入 text 长度: {len(text)} 字")
print(f"前 200 字预览: {text[:200]}\n")

client = get_llm_client()
t0 = time.time()
resp = client.chat.completions.create(
    model=TEST_MODEL,
    messages=[
        {"role": "system", "content": "你是主题提取助手，严格按 JSON 数组输出。"},
        {"role": "user", "content": STAGE1_PROMPT.format(history=text, turn_count=len(TURNS))},
    ],
    temperature=0.1,
    max_tokens=2000,
)
elapsed = time.time() - t0
content = resp.choices[0].message.content
print(f"输出耗时: {elapsed:.2f}s")
print(f"finish_reason: {resp.choices[0].finish_reason}")
print(f"output len: {len(content) if content else 0}")
print(f"usage: {resp.usage}")
print(f"\n--- raw output ---")
print(repr(content)[:2000])
print(f"\n--- end ---")
