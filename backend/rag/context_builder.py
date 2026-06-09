"""上下文构建器：滑动窗口 + token 预算 + 引用归因。

核心功能：
  1. format_context_with_citations：检索结果按 [1][2][3] 编号注入
  2. build_messages：token 预算制滑动窗口，从最新历史往前填充
"""
from __future__ import annotations


def _estimate_tokens(text: str) -> int:
    """粗估 token 数：中文 1 字 ≈ 1.5 token，英文 1 词 ≈ 1 token。"""
    cn_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    en_words = len(text.split())
    return int(cn_chars * 1.5 + en_words)


def format_context_with_citations(docs: list[dict]) -> str:
    """把检索结果按编号拼接，支持引用归因。

    >>> docs = [{"content": "BLAST 是...", "metadata": {"source": "blast.md"}}]
    >>> format_context_with_citations(docs)
    '[1] [来源: blast.md]\\nBLAST 是...'
    """
    parts = []
    for i, doc in enumerate(docs, 1):
        source = doc.get("metadata", {}).get("source", "未知来源")
        content = doc.get("content", "")
        parts.append(f"[{i}] [来源: {source}]\n{content}")
    return "\n\n---\n\n".join(parts)


def build_messages(
    system_prompt: str,
    query: str,
    history: list[dict] | None = None,
    max_history_tokens: int = 2000,
) -> list[dict]:
    """构建 LLM 消息列表，带 token 预算滑动窗口。

    流程：
      1. system prompt（含检索 context）
      2. 从最新历史往前填充，直到 token 预算用完
      3. 当前 query

    C3 记忆注入支持：
      - history 里的 role='system' 消息会合并到 system_prompt 头部
        （用于注入 30 轮滚动摘要）
      - 其余 history 按 user/assistant 滑动窗口填充

    >>> msgs = build_messages("sys", "hello", [{"role": "user", "content": "hi"}], max_history_tokens=100)
    >>> len(msgs)
    3
    """
    messages: list[dict] = []

    # ── C3 注入：把 history 里的 system 消息合并到 system_prompt 头部 ──
    extra_system_parts: list[str] = []
    if history:
        for msg in history:
            if msg.get("role") == "system":
                content = (msg.get("content") or "").strip()
                if content:
                    extra_system_parts.append(content)
    if extra_system_parts:
        system_prompt = "\n\n".join(extra_system_parts) + "\n\n" + system_prompt

    messages.append({"role": "system", "content": system_prompt})

    if history:
        selected: list[dict] = []
        used_tokens = 0
        # 从最新往前遍历
        for msg in reversed(history):
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role not in ("user", "assistant") or not content:
                continue
            msg_tokens = _estimate_tokens(content)
            if used_tokens + msg_tokens > max_history_tokens:
                break
            selected.insert(0, {"role": role, "content": content})
            used_tokens += msg_tokens
        messages.extend(selected)

    messages.append({"role": "user", "content": query})
    return messages


if __name__ == "__main__":
    import doctest
    doctest.testmod(verbose=True)
