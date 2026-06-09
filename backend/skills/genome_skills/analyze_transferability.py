"""analyze_transferability skill：跨物种可转移性分析。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class AnalyzeTransferabilitySkill(BaseSkill):
    name: ClassVar[str] = "analyze_transferability"
    description: ClassVar[str] = (
        "分析标记（如 SSR、SNP）在不同物种间的可转移性。"
        "输出每个标记在目标物种中的扩增成功率。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/transferability"
    tags: ClassVar[list[str]] = ["analysis", "marker"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "marker_type": {
                "type": "string",
                "description": "标记类型，如 'SSR'、'SNP'",
            },
            "source_species": {
                "type": "string",
                "description": "源物种",
            },
            "target_species": {
                "type": "string",
                "description": "目标物种",
            },
        },
        "required": ["marker_type", "source_species", "target_species"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        marker_type = (params.get("marker_type") or "").strip()
        source = (params.get("source_species") or "").strip()
        target = (params.get("target_species") or "").strip()
        if not all([marker_type, source, target]):
            raise SkillParamError(self.name, "需要指定 marker_type/source/target")

        return {
            "type": "transferability_analysis_results",
            "marker_type": marker_type,
            "source_species": source,
            "target_species": target,
            "message": "跨物种可转移性分析功能待接入实际服务",
        }
