"""多轮 query 改写：把依赖上下文的 query 重写为 standalone query。"""
from __future__ import annotations

from config import settings


SYSTEM_PROMPT = """你是查询改写助手。给定一段多轮对话历史和当前用户问题，请把当前问题改写为一个独立的、能够脱离上下文被检索的查询。

改写要求：
1. 如果当前问题本身已经是独立的（不含代词指代），原样返回
2. 如果包含"它/这个/那种/上面的/前面那个"等指代词，替换为上文出现的具体概念
3. 保留原问题的所有技术名词、实体名
4. 用中文输出，只输出改写后的 query，不要解释

【历史】
{history}

【当前问题】
{query}

【改写后】"""


def rewrite_with_history(query: str, history: list[dict], max_turns: int = 3) -> str:
    if not history or not query or not query.strip():
        return query

    recent = history[-max_turns * 2 :]
    hist_lines: list[str] = []
    for msg in recent:
        role = msg.get("role", "")
        content = (msg.get("content", "") or "").strip()
        if not content or role not in ("user", "assistant"):
            continue
        hist_lines.append(f"{role}: {content[:200]}")

    if not hist_lines:
        return query

    history_text = "\n".join(hist_lines)
    prompt = SYSTEM_PROMPT.format(history=history_text, query=query)

    try:
        from rag.generator import get_llm_client
        client = get_llm_client()
        response = client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=200,
        )
        rewritten = (response.choices[0].message.content or "").strip()
        if rewritten and len(rewritten) < 500 and "【改写后】" not in rewritten:
            return rewritten
    except Exception:
        pass
    return query


def heuristic_rewrite(query: str, history: list[dict], max_turns: int = 2) -> str:
    if not history or not query:
        return query
    q = query.strip()
    pron_refs = ["它", "这个", "那个", "那种", "上面", "前面", "这", "那", "他们的", "它的"]
    needs_rewrite = any(p in q for p in pron_refs)
    if not needs_rewrite:
        return q
    last_user = ""
    for msg in reversed(history):
        if msg.get("role") == "user":
            last_user = (msg.get("content") or "").strip()
            break
    if last_user:
        return f"{last_user} {q}".strip()
    return q
