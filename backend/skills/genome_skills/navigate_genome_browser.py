"""navigate_genome_browser skill：基因组浏览器导航。"""
from typing import Any, ClassVar

from .base import BaseSkill


class NavigateGenomeBrowserSkill(BaseSkill):
    name: ClassVar[str] = "navigate_genome_browser"
    description: ClassVar[str] = (
        "打开 JBrowse 基因组浏览器并定位到特定物种的染色体区域。"
        "支持中英文物种名、染色体编号、起止位置。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/jbrowse"
    tags: ClassVar[list[str]] = ["navigation", "genome"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "species": {
                "type": "string",
                "description": "物种名称，支持中英文",
            },
            "chromosome": {
                "type": "string",
                "description": "染色体编号，如 'Chr1'、'chr1'",
            },
            "start": {
                "type": "integer",
                "description": "起始位置（数字）",
            },
            "end": {
                "type": "integer",
                "description": "结束位置（数字）",
            },
        },
        "required": ["species"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "genome_browser_navigation",
            "species": params.get("species"),
            "location": {
                "chromosome": params.get("chromosome"),
                "start": params.get("start"),
                "end": params.get("end"),
            },
            "message": "正在打开基因组浏览器...",
        }
