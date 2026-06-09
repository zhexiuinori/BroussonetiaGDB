"""看 stage1 实际输出的 raw 文本。"""
import sys
sys.path.insert(0, "/home/Hanying/Genebrowse/testGenebrowse/RAG前后端/backend")
from rag import chat_store
from rag.generator import get_llm_client

TEST_MODEL = "meta/llama-3.1-70b-instruct"

sid = chat_store.create_session(title="debug-stage1")
TURNS = [
    ("什么是 BLAST？", "BLAST 是 Basic Local Alignment Search Tool 的缩写"),
    ("BLASTX 与 BLASTP 有什么区别？", "BLASTX 将核酸翻译成蛋白比对蛋白库"),
    ("e-value 阈值推荐多少？", "一般 1e-5 是较严格的阈值"),
    ("Broussonetia papyrifera 基因组大小？", "B. papyrifera 基因组约 387 Mb"),
    ("如何做 SSR 标记开发？", "用 MISA 工具扫描基因组 1-6 bp 重复基元"),
    ("转录组 FPKM 怎么计算？", "FPKM = (reads × 10^9) / (gene_length × total_reads)"),
    ("MYB 转录因子家族有什么功能？", "MYB 家族参与次生代谢"),
    ("染色体级别组装怎么做？", "通常用 Hi-C 数据辅助挂载"),
    ("Hi-C 挂载原理？", "Hi-C 捕获空间邻近的染色质互作"),
    ("基因家族扩张收缩分析用什么工具？", "常用 CAFE5"),
    ("Ka/Ks 怎么解读？", "Ka/Ks > 1 表示正选择"),
    ("如何评估基因组组装质量？", "用 BUSCO 评估完整性"),
    ("什么是 LAI？", "LAI = LTR Assembly Index"),
    ("如何做基因功能注释？", "整合 InterProScan、Blast2GO、KEGG"),
    ("orthofinder 怎么用？", "OrthoFinder 用 DIAMOND 比对"),
    ("如何画 Circos 基因组圈图？", "用 Circos 或 shinyCircos"),
]
for i, (q, a) in enumerate(TURNS):
    chat_store.upsert_message(sid, "user", f"第{i+1}轮：{q}")
    chat_store.upsert_message(sid, "assistant", a)

text = chat_store.build_summary_text(sid, 10)
print(f"build_summary_text 输出: {len(text)} 字\n")
print("--- text 前 600 字 ---")
print(text[:600])
print("...\n")

client = get_llm_client()
resp = client.chat.completions.create(
    model=TEST_MODEL,
    messages=[
        {"role": "system", "content": "你是主题提取助手，严格按 JSON 数组输出。"},
        {"role": "user", "content": f"实际对话（共 16 轮）：\n\n{text}\n\n请输出 JSON 数组，每轮一个元素："},
    ],
    temperature=0.1,
    max_tokens=3000,
)
out = resp.choices[0].message.content
print(f"\nLLM 输出 ({len(out)} 字):\n{out}")

# 清理
with chat_store._connect() as conn:
    conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))
