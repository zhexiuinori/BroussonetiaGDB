"""get_sample_info skill：样本数据查询。"""
from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class GetSampleInfoSkill(BaseSkill):
    name: ClassVar[str] = "get_sample_info"
    description: ClassVar[str] = (
        "查询样本的元数据信息（来源、组织、测序平台等）。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/Search"
    tags: ClassVar[list[str]] = ["query", "sample"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "sample_id": {
                "type": "string",
                "description": "样本 ID",
            },
        },
        "required": ["sample_id"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        sample_id = (params.get("sample_id") or "").strip()
        if not sample_id:
            raise SkillParamError(self.name, "样本 ID 不能为空")

        return {
            "type": "sample_info",
            "sample": {
                "id": sample_id,
                "message": "样本数据查询功能待接入数据库",
            },
        }
