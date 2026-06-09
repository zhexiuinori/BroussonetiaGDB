"""调试 LLM 阶段 1 返回值。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag.generator import get_llm_client
from config import settings

client = get_llm_client()
text = """用户: 什么是 BLAST
助手: BLAST 是 Basic Local Alignment Search Tool 的缩写
用户: e-value 阈值
助手: 一般 1e-5 较严格"""

resp = client.chat.completions.create(
    model=settings.LLM_MODEL,
    messages=[
        {"role": "system", "content": "你是主题提取助手。"},
        {"role": "user", "content": f"提取主题：\n{text}"},
    ],
    temperature=0.1,
    max_tokens=200,
)
print("response type:", type(resp))
print("choices count:", len(resp.choices))
msg = resp.choices[0].message
print("message content:", repr(msg.content))
print("message role:", msg.role)
print("finish_reason:", resp.choices[0].finish_reason)
print("usage:", resp.usage)
