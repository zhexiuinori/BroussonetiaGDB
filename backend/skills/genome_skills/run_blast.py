"""run_blast skill：BLAST 序列比对。

对用户提供的核苷酸或蛋白质序列进行 BLAST 比对分析。
（执行体当前为 stub，待接入真实 BLAST 服务）
"""
from __future__ import annotations

from typing import Any, ClassVar

from .base import BaseSkill, SkillParamError


class RunBlastSkill(BaseSkill):
    name: ClassVar[str] = "run_blast"
    description: ClassVar[str] = (
        "对用户提供的核苷酸或蛋白质序列进行 BLAST 比对分析。"
        "支持 FASTA 格式或纯序列字符串。"
    )
    requires_navigation: ClassVar[bool] = True
    navigation_path: ClassVar[str] = "/tools/blash"
    tags: ClassVar[list[str]] = ["sequence", "analysis"]

    parameters_schema: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "sequence": {
                "type": "string",
                "description": "FASTA 格式或纯序列字符串",
            },
            "database": {
                "type": "string",
                "default": "default",
                "description": "BLAST 数据库名称",
            },
            "evalue": {
                "type": "number",
                "default": 10,
                "description": "E-value 阈值",
            },
            "max_hits": {
                "type": "integer",
                "default": 50,
                "description": "最大结果数",
            },
        },
        "required": ["sequence"],
    }

    async def run(self, params: dict[str, Any]) -> dict[str, Any]:
        sequence = (params.get("sequence") or "").strip()
        if not sequence:
            raise SkillParamError(self.name, "BLAST 序列不能为空")
        if len(sequence) > 100_000:
            raise SkillParamError(self.name, "序列超过 100KB 上限")

        return {
            "type": "blast_results",
            "total_hits": 0,
            "hits": [],
            "input": {
                "sequence_length": len(sequence),
                "database": params.get("database", "default"),
                "evalue": params.get("evalue", 10),
                "max_hits": params.get("max_hits", 50),
            },
            "message": "BLAST 分析功能待接入实际 BLAST 服务",
        }
