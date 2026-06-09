"""OpenAI Function Calling 格式适配器。

把 BaseSkill 转成 OpenAI 工具描述格式（ChatCompletion.tools）。
让任何支持 OpenAI 接口的 LLM（OpenAI / 兼容 API）都能直接用。
"""
from __future__ import annotations

from typing import Any

from .base import BaseSkill


def to_openai_tool(skill: BaseSkill) -> dict[str, Any]:
    """单个 skill → OpenAI tool 格式。

    格式参考：https://platform.openai.com/docs/guides/function-calling
    """
    return {
        "type": "function",
        "function": {
            "name": skill.name,
            "description": skill.description,
            "parameters": skill.parameters_schema,
        },
    }


def to_openai_tools(skills: list[BaseSkill]) -> list[dict[str, Any]]:
    """批量转换。"""
    return [to_openai_tool(s) for s in skills]


def parse_openai_tool_call(tool_call) -> dict[str, Any]:
    """解析 OpenAI 返回的 tool_call 对象。

    Args:
        tool_call: openai.types.chat.ChatCompletionMessageToolCall 实例

    Returns:
        {"action": ..., "parameters": ..., ...} 字典
    """
    import json
    return {
        "action": tool_call.function.name,
        "parameters": json.loads(tool_call.function.arguments or "{}"),
    }
