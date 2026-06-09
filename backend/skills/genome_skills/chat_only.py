"""chat_only skill：纯聊天/帮助。

非工具类对话的 fallback：问候、感谢、能力介绍等。
"""
from typing import Any, ClassVar

from .base import BaseSkill


class ChatOnlySkill(BaseSkill):
    name: ClassVar[str] = "chat_only"
    description: ClassVar[str] = (
        "回答一般性问题、提供使用指导、解释专业术语。"
        "用于普通对话（问候、感谢、告别等）。"
    )
    requires_navigation: ClassVar[bool] = False
    navigation_path: ClassVar[str] = ""
    tags: ClassVar[list[str]] = ["chat", "fallback"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {},
        "required": [],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "chat",
            "message": "你好！我是构属植物基因组数据库 AI 助手。",
        }
