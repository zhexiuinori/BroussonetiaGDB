"""search_ssr skill：SSR 标记搜索。

查找简单序列重复（SSR / 微卫星）标记。
"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class SearchSsrSkill(BaseSkill):
    name: ClassVar[str] = "search_ssr"
    description: ClassVar[str] = (
        "查找简单序列重复（SSR）标记。"
        "输入重复单元（如 AT、ATG），返回匹配的 SSR 标记列表。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/ssrfinder"
    tags: ClassVar[list[str]] = ["marker", "search"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "motif": {
                "type": "string",
                "description": "重复单元，如 'AT'、'ATG'、'AAT'",
            },
            "min_repeats": {
                "type": "integer",
                "default": 10,
                "description": "最小重复次数",
            },
            "species": {
                "type": "string",
                "default": None,
                "description": "限定物种（可选）",
            },
        },
        "required": ["motif"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        motif = (params.get("motif") or "").strip().upper()
        if not motif:
            raise SkillParamError(self.name, "SSR 重复单元不能为空")
        if not all(c in "ACGT" for c in motif):
            raise SkillParamError(self.name, f"motif 含非法碱基: {motif}")

        return {
            "type": "ssr_results",
            "total_markers": 0,
            "markers": [],
            "input": {
                "motif": motif,
                "min_repeats": params.get("min_repeats", 10),
                "species": params.get("species"),
            },
            "message": "SSR 搜索功能待接入实际 SSR 服务",
        }
