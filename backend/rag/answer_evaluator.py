"""答案质量评估（LLM-as-judge）。

评估维度：
  - Groundedness：回答是否被 context 支持（0-1）
  - Relevance：回答是否跟 query 相关（0-1）
  - Coherence：回答是否连贯（0-1）

使用方式：
  - 默认用同一个 LLM 做 judge
  - 返回 3 个分数 + 1 个综合分
  - 可选：只评 groundedness（最快）
"""
from __future__ import annotations

from openai import OpenAI
from config import settings


JUDGE_PROMPT = """你是一个答案质量评估器。请对以下回答进行评分。

用户问题：{query}

参考资料：
{context}

AI 回答：
{answer}

请按以下维度评分（0-1 分，保留两位小数）：

1. **Groundedness（事实依据）**：回答中的事实是否被参考资料支持？
   - 1.0：所有事实都有资料支持
   - 0.5：部分事实有支持，部分是推断
   - 0.0：回答与资料矛盾或完全无依据

2. **Relevance（相关性）**：回答是否切题？
   - 1.0：完全切题
   - 0.5：部分相关
   - 0.0：完全不相关

3. **Coherence（连贯性）**：回答是否逻辑连贯？
   - 1.0：逻辑清晰连贯
   - 0.5：部分连贯
   - 0.0：逻辑混乱

请严格按以下 JSON 格式输出，不要输出其他内容：
{{"groundedness": 0.00, "relevance": 0.00, "coherence": 0.00}}
"""


def evaluate_answer(
    query: str,
    context: str,
    answer: str,
    model: str | None = None,
) -> dict:
    """评估答案质量，返回 3 个分数。"""
    client = OpenAI(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_API_URL.replace("/chat/completions", "").replace("/v1/chat/completions", "/v1"),
    )

    prompt = JUDGE_PROMPT.format(query=query, context=context[:3000], answer=answer[:2000])

    try:
        resp = client.chat.completions.create(
            model=model or settings.LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=200,
        )
        text = resp.choices[0].message.content
        if text is None:
            return {
                "groundedness": 0.0,
                "relevance": 0.0,
                "coherence": 0.0,
                "overall": 0.0,
                "error": "LLM returned None content",
            }
        text = text.strip()

        # 解析 JSON
        import json
        # 提取 JSON 部分（可能被 markdown 包裹）
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        scores = json.loads(text)

        # 计算综合分
        g = scores.get("groundedness", 0)
        r = scores.get("relevance", 0)
        c = scores.get("coherence", 0)
        scores["overall"] = round(0.4 * g + 0.4 * r + 0.2 * c, 2)
        return scores

    except Exception as e:
        return {
            "groundedness": 0.0,
            "relevance": 0.0,
            "coherence": 0.0,
            "overall": 0.0,
            "error": str(e),
        }
