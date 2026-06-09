"""query_genotyping skill：基因分型数据查询。"""
from typing import Any, ClassVar

from .base import BaseSkill


class QueryGenotypingSkill(BaseSkill):
    name: ClassVar[str] = "query_genotyping"
    description: ClassVar[str] = (
        "查询基因分型（Genotyping）结果数据。"
        "支持按 marker_id、sample_id、species 组合筛选。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/genotyping"
    tags: ClassVar[list[str]] = ["query", "genotyping"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "marker_id": {
                "type": "string",
                "description": "标记 ID（可选）",
            },
            "sample_id": {
                "type": "string",
                "description": "样本 ID（可选）",
            },
            "species": {
                "type": "string",
                "description": "物种名称（可选）",
            },
        },
        "required": [],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "genotyping_results",
            "query": {
                "marker_id": params.get("marker_id"),
                "sample_id": params.get("sample_id"),
                "species": params.get("species"),
            },
            "message": "基因分型数据查询功能待接入数据库",
        }
