"""核心数据模型：BaseSkill 基类 + ToolCall + SkillResult。

所有 skill 必须继承 BaseSkill，实现 `run()` 方法。
参数和返回均使用 Pydantic 模型，自动校验 + JSON 序列化。
"""
from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from typing import Any, ClassVar

from pydantic import BaseModel, Field


# ============================================================
# 数据模型
# ============================================================

class ToolCall(BaseModel):
    """LLM 选出来的工具调用（来自 OpenAI function calling / 自家 LLM）。"""
    action: str = Field(..., description="skill 名称，如 'run_blast'")
    parameters: dict[str, Any] = Field(default_factory=dict)
    user_facing_message: str = Field(
        default="", description="给用户看的友好提示"
    )
    requires_navigation: bool = False
    navigation_path: str = ""


class SkillResult(BaseModel):
    """Skill 执行结果（统一返回格式）。"""
    success: bool = True
    action: str
    type: str = ""                          # "blast_results" / "ssr_results" / ...
    data: dict[str, Any] = Field(default_factory=dict)
    message: str = ""
    error: str = ""

    @classmethod
    def fail(cls, action: str, error: str) -> "SkillResult":
        return cls(success=False, action=action, error=error)

    def to_response_dict(self) -> dict[str, Any]:
        """转成给前端的字典（含 success 标志）。"""
        return self.model_dump(exclude_none=True)


# ============================================================
# 异常类
# ============================================================

class SkillError(Exception):
    """Skill 执行错误的基类。"""
    def __init__(self, skill_name: str, message: str):
        self.skill_name = skill_name
        self.message = message
        super().__init__(f"[{skill_name}] {message}")


class UnknownSkillError(SkillError):
    """Registry 找不到对应 skill。"""
    def __init__(self, skill_name: str):
        super().__init__(skill_name, f"未注册 skill: {skill_name}")


class SkillParamError(SkillError):
    """参数校验失败。"""
    pass


# ============================================================
# 基类
# ============================================================

class BaseSkill(ABC):
    """所有 skill 的基类。

    子类需实现：
      - name: str
      - description: str
      - parameters_schema: dict
      - async run(params: dict) -> dict
    """

    # ── 必须由子类重写的 ClassVar ──
    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    parameters_schema: ClassVar[dict[str, Any]] = {}
    requires_navigation: ClassVar[bool] = False
    navigation_path: ClassVar[str] = ""

    # ── 可选重写 ──
    tags: ClassVar[list[str]] = []              # 用于 LLM 路由提示

    # ── 必须由子类实现 ──
    @abstractmethod
    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        """执行 skill，返回结构化结果字典。"""
        raise NotImplementedError

    # ── 辅助方法 ──

    def to_prompt_dict(self) -> dict[str, Any]:
        """转成喂给 LLM 的工具描述（用于 prompt 拼装）。"""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters_schema,
            "requires_navigation": self.requires_navigation,
            "navigation_path": self.navigation_path,
        }

    async def safe_run(self, params: dict[str, Any]) -> SkillResult:
        """包装 run()，自动捕获异常并转成 SkillResult。"""
        try:
            data = await self.run(params)
            return SkillResult(
                success=True,
                action=self.name,
                type=data.get("type", ""),
                data=data,
                message=data.get("message", ""),
            )
        except SkillError as e:
            return SkillResult.fail(self.name, e.message)
        except Exception as e:  # noqa: BLE001
            return SkillResult.fail(self.name, f"未捕获错误: {e!r}")

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r}>"
