"""Skill 注册中心：管理所有 skill 的注册、查询、执行。"""
from __future__ import annotations

import logging
from typing import Iterable

from .base import BaseSkill, SkillResult, ToolCall, UnknownSkillError

logger = logging.getLogger(__name__)


class SkillRegistry:
    """Skill 容器，支持注册、查询、批量执行。"""

    def __init__(self, skills: Iterable[BaseSkill] | None = None):
        self._skills: dict[str, BaseSkill] = {}
        if skills:
            for s in skills:
                self.register(s)

    # ── 注册 ──

    def register(self, skill: BaseSkill) -> None:
        """注册一个 skill。重复注册会覆盖。"""
        if not skill.name:
            raise ValueError(f"skill {skill!r} 必须设置 name")
        if skill.name in self._skills:
            logger.warning("skill %r 被覆盖", skill.name)
        self._skills[skill.name] = skill

    def unregister(self, name: str) -> None:
        self._skills.pop(name, None)

    # ── 查询 ──

    def get(self, name: str) -> BaseSkill:
        if name not in self._skills:
            raise UnknownSkillError(name)
        return self._skills[name]

    def try_get(self, name: str) -> BaseSkill | None:
        return self._skills.get(name)

    def list_names(self) -> list[str]:
        return list(self._skills.keys())

    def list_skills(self) -> list[BaseSkill]:
        return list(self._skills.values())

    def __contains__(self, name: str) -> bool:
        return name in self._skills

    def __len__(self) -> int:
        return len(self._skills)

    def __iter__(self):
        return iter(self._skills.values())

    # ── 执行 ──

    async def execute(self, tool_call: ToolCall) -> SkillResult:
        """根据 ToolCall 执行对应 skill。"""
        skill = self.try_get(tool_call.action)
        if skill is None:
            return SkillResult.fail(tool_call.action, f"未注册 skill: {tool_call.action}")
        return await skill.safe_run(tool_call.parameters)

    async def execute_many(self, tool_calls: list[ToolCall]) -> list[SkillResult]:
        """批量执行（按顺序，不并发）。"""
        return [await self.execute(tc) for tc in tool_calls]

    # ── 提示词拼装 ──

    def to_prompt_description(self) -> str:
        """把全部 skill 转成可喂给 LLM 的工具描述（人类可读）。"""
        lines = []
        for i, s in enumerate(self.list_skills(), 1):
            nav = f" (导航: {s.navigation_path})" if s.requires_navigation else ""
            lines.append(
                f"{i}. **{s.name}**: {s.description}{nav}\n"
                f"   参数: `{list(s.parameters_schema.get('properties', {}).keys())}`"
            )
        return "\n".join(lines)

    def to_openai_tools(self) -> list[dict]:
        """转成 OpenAI function calling 格式。"""
        from .openai_adapter import to_openai_tool
        return [to_openai_tool(s) for s in self.list_skills()]

    @classmethod
    def default(cls) -> "SkillRegistry":
        """注册全部 12 个内置 skill。"""
        from . import all_skills
        return cls(all_skills.BUILTIN_SKILLS)
