"""run_network_analysis skill：网络分析。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class RunNetworkAnalysisSkill(BaseSkill):
    name: ClassVar[str] = "run_network_analysis"
    description: ClassVar[str] = (
        "进行基因调控网络或蛋白质相互作用网络分析。"
        "支持 gene_coexpression、protein_interaction 等类型。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/Network"
    tags: ClassVar[list[str]] = ["analysis", "network"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "analysis_type": {
                "type": "string",
                "description": "分析类型，如 'gene_coexpression'、'protein_interaction'",
            },
            "gene_list": {
                "type": "string",
                "description": "基因列表，逗号分隔（可选）",
            },
        },
        "required": ["analysis_type"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        analysis_type = (params.get("analysis_type") or "").strip()
        if not analysis_type:
            raise SkillParamError(self.name, "分析类型不能为空")

        gene_list_str = (params.get("gene_list") or "").strip()
        gene_list = (
            [g.strip() for g in gene_list_str.split(",") if g.strip()]
            if gene_list_str else []
        )

        return {
            "type": "network_analysis_results",
            "analysis_type": analysis_type,
            "genes": gene_list,
            "message": "网络分析功能待接入实际服务",
        }
