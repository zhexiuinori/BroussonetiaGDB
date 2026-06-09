"""run_de_analysis skill：差异表达分析。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class RunDeAnalysisSkill(BaseSkill):
    name: ClassVar[str] = "run_de_analysis"
    description: ClassVar[str] = (
        "分析两组样本之间的差异表达基因（DEG）。"
        "返回上下调基因列表、fold change、p-value 等。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/de"
    tags: ClassVar[list[str]] = ["expression", "analysis"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "sample_group_1": {
                "type": "string",
                "description": "第一组样本 ID，逗号分隔",
            },
            "sample_group_2": {
                "type": "string",
                "description": "第二组样本 ID，逗号分隔",
            },
            "fold_change_threshold": {
                "type": "number",
                "default": 2,
                "description": "Fold Change 阈值",
            },
            "p_value_threshold": {
                "type": "number",
                "default": 0.05,
                "description": "P-value 阈值",
            },
        },
        "required": ["sample_group_1", "sample_group_2"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        g1 = (params.get("sample_group_1") or "").strip()
        g2 = (params.get("sample_group_2") or "").strip()
        if not g1 or not g2:
            raise SkillParamError(self.name, "需要指定两个样本组")

        return {
            "type": "de_analysis_results",
            "total_deg": 0,
            "upregulated": 0,
            "downregulated": 0,
            "genes": [],
            "input": {
                "group1": g1,
                "group2": g2,
                "fold_change_threshold": params.get("fold_change_threshold", 2),
                "p_value_threshold": params.get("p_value_threshold", 0.05),
            },
            "message": "DE 分析功能待接入实际 DE 服务",
        }
