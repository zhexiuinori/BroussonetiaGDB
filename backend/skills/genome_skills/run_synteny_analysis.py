"""run_synteny_analysis skill：共线性分析。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class RunSyntenyAnalysisSkill(BaseSkill):
    name: ClassVar[str] = "run_synteny_analysis"
    description: ClassVar[str] = (
        "进行基因组共线性（Synteny）分析。"
        "比较两个物种间基因顺序的保守性。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/synteny"
    tags: ClassVar[list[str]] = ["analysis", "synteny"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "species1": {
                "type": "string",
                "description": "第一个物种",
            },
            "species2": {
                "type": "string",
                "description": "第二个物种",
            },
            "chromosome1": {
                "type": "string",
                "description": "第一个物种的染色体（可选）",
            },
            "chromosome2": {
                "type": "string",
                "description": "第二个物种的染色体（可选）",
            },
        },
        "required": ["species1", "species2"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        s1 = (params.get("species1") or "").strip()
        s2 = (params.get("species2") or "").strip()
        if not s1 or not s2:
            raise SkillParamError(self.name, "需要指定两个物种")

        return {
            "type": "synteny_analysis_results",
            "species1": s1,
            "species2": s2,
            "chromosomes": {
                "species1": params.get("chromosome1"),
                "species2": params.get("chromosome2"),
            },
            "message": "共线性分析功能待接入实际服务",
        }
