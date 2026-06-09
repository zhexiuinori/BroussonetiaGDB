"""LLM 工具选择器：把用户 query 路由到合适的 skill。

支持两种模式：
  1. openai：直接用 OpenAI function calling（最稳）
  2. prompt：把工具列表拼到 prompt，让 LLM 返回 JSON
"""
from __future__ import annotations

import json
import logging
from typing import Any, Protocol

from .base import BaseSkill, ToolCall
from .registry import SkillRegistry

logger = logging.getLogger(__name__)


# ============================================================
# LLM Client Protocol（不依赖具体 SDK）
# ============================================================

class LLMClient(Protocol):
    """LLM 客户端的最小协议。

    任何实现了 async chat(messages, **kwargs) -> str 的对象都能用。
    兼容 OpenAI、Anthropic、自家 LLM。
    """
    async def chat(self, messages: list[dict], **kwargs) -> str: ...


# ============================================================
# Prompt 模式
# ============================================================

SELECTOR_PROMPT = """你是构属植物基因组数据库的工具路由器。你的任务是：分析用户 query，从下列工具中选一个最合适的，并提取参数。

【可用工具】
{tool_descriptions}

【严格输出 JSON 格式】
{{
  "action": "工具名（必须从上面列表中选）",
  "parameters": {{"参数名": "参数值"}},
  "user_facing_message": "给用户看的友好提示（中文，1 句话）",
  "requires_navigation": true/false,
  "navigation_path": "/tools/xxx 或留空"
}}

【用户 query】
{query}

【输出】（仅输出 JSON，不要其他文字）："""


class PromptSelector:
    """用 prompt 工程 + LLM JSON 输出做工具选择。"""

    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def select(
        self, query: str, registry: SkillRegistry
    ) -> ToolCall | None:
        prompt = SELECTOR_PROMPT.format(
            tool_descriptions=registry.to_prompt_description(),
            query=query,
        )
        try:
            response = await self.llm.chat(
                [{"role": "user", "content": prompt}],
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            data = json.loads(response)
            if not data.get("action") or data["action"] not in registry:
                return None
            return ToolCall(**data)
        except Exception as e:  # noqa: BLE001
            logger.error("[PromptSelector] 选 tool 失败: %s", e)
            return None


# ============================================================
# OpenAI Function Calling 模式
# ============================================================

class OpenAISelector:
    """用 OpenAI function calling 原生支持做工具选择。"""

    def __init__(self, openai_client: Any, model: str = "gpt-4o-mini"):
        self.client = openai_client
        self.model = model

    async def select(
        self, query: str, registry: SkillRegistry
    ) -> ToolCall | None:
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": query}],
                tools=registry.to_openai_tools(),
                tool_choice="auto",
            )
            msg = response.choices[0].message
            if not msg.tool_calls:
                return None
            tc = msg.tool_calls[0]
            import json
            return ToolCall(
                action=tc.function.name,
                parameters=json.loads(tc.function.arguments or "{}"),
            )
        except Exception as e:  # noqa: BLE001
            logger.error("[OpenAISelector] 选 tool 失败: %s", e)
            return None
