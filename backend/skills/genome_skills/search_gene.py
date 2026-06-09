"""search_gene skill：基因信息查询。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class SearchGeneSkill(BaseSkill):
    name: ClassVar[str] = "search_gene"
    description: ClassVar[str] = (
        "查询特定基因的详细信息。"
        "支持 gene_id 搜索（如 BpChr01G00001、AT1G01010）。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/Search"
    tags: ClassVar[list[str]] = ["query", "gene"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "gene_id": {
                "type": "string",
                "description": "基因 ID，支持多种格式",
            },
        },
        "required": ["gene_id"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        gene_id = (params.get("gene_id") or "").strip()
        if not gene_id:
            raise SkillParamError(self.name, "基因 ID 不能为空")

        return {
            "type": "gene_info",
            "gene": {
                "id": gene_id,
                "message": "基因信息查询功能待接入数据库",
            },
        }
