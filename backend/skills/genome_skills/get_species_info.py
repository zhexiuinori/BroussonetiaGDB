"""get_species_info skill：物种信息查询。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class GetSpeciesInfoSkill(BaseSkill):
    name: ClassVar[str] = "get_species_info"
    description: ClassVar[str] = (
        "获取物种的基本信息和统计数据。"
        "支持中英文物种名和模糊匹配。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/Genomes"
    tags: ClassVar[list[str]] = ["query", "species"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "species_name": {
                "type": "string",
                "description": "物种名称，支持中英文",
            },
        },
        "required": ["species_name"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        species_name = (params.get("species_name") or "").strip()
        if not species_name:
            raise SkillParamError(self.name, "物种名不能为空")

        return {
            "type": "species_info",
            "species": {
                "name": species_name,
                "message": "物种信息查询功能待接入数据库",
            },
        }
