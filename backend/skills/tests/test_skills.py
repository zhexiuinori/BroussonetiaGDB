"""pytest 单测：覆盖 Registry、ToolCall、各 skill 的 run() 方法。"""
import asyncio
import pytest

from genome_skills import (
    BaseSkill,
    SkillError,
    SkillRegistry,
    ToolCall,
    UnknownSkillError,
    to_openai_tool,
)
from genome_skills.run_blast import RunBlastSkill
from genome_skills.search_ssr import SearchSsrSkill
from genome_skills.run_de_analysis import RunDeAnalysisSkill
from genome_skills.search_gene import SearchGeneSkill
from genome_skills.analyze_transferability import AnalyzeTransferabilitySkill


# ============================================================
# Registry
# ============================================================

def test_registry_default_has_12_skills():
    registry = SkillRegistry.default()
    assert len(registry) == 12


def test_registry_register_and_get():
    registry = SkillRegistry()
    registry.register(RunBlastSkill())
    assert "run_blast" in registry
    assert registry.get("run_blast").name == "run_blast"


def test_registry_get_unknown_raises():
    registry = SkillRegistry()
    with pytest.raises(UnknownSkillError):
        registry.get("nonexistent_skill")


def test_registry_execute_unknown_returns_fail():
    registry = SkillRegistry()
    tc = ToolCall(action="nonexistent", parameters={})
    result = asyncio.run(registry.execute(tc))
    assert not result.success
    assert "未注册" in result.error


def test_registry_to_openai_tools_returns_12():
    registry = SkillRegistry.default()
    tools = registry.to_openai_tools()
    assert len(tools) == 12
    assert all(t["type"] == "function" for t in tools)
    assert "function" in tools[0]
    assert tools[0]["function"]["name"] == "run_blast"


# ============================================================
# run_blast
# ============================================================

def test_run_blast_success():
    skill = RunBlastSkill()
    result = asyncio.run(skill.run({"sequence": "ATCGATCG"}))
    assert result["type"] == "blast_results"
    assert result["input"]["sequence_length"] == 8


def test_run_blast_empty_sequence_raises():
    skill = RunBlastSkill()
    with pytest.raises(SkillError):
        asyncio.run(skill.run({"sequence": ""}))


# ============================================================
# search_ssr
# ============================================================

def test_search_ssr_lowercases_motif():
    skill = SearchSsrSkill()
    result = asyncio.run(skill.run({"motif": "at", "min_repeats": 10}))
    assert result["input"]["motif"] == "AT"


def test_search_ssr_invalid_motif_raises():
    skill = SearchSsrSkill()
    with pytest.raises(SkillError):
        asyncio.run(skill.run({"motif": "XYZ"}))


# ============================================================
# run_de_analysis
# ============================================================

def test_run_de_analysis_requires_both_groups():
    skill = RunDeAnalysisSkill()
    with pytest.raises(SkillError):
        asyncio.run(skill.run({"sample_group_1": "A1,A2"}))


def test_run_de_analysis_success():
    skill = RunDeAnalysisSkill()
    result = asyncio.run(skill.run({
        "sample_group_1": "A1,A2",
        "sample_group_2": "B1,B2",
        "fold_change_threshold": 1.5,
    }))
    assert result["type"] == "de_analysis_results"
    assert result["input"]["fold_change_threshold"] == 1.5


# ============================================================
# OpenAI 格式转换
# ============================================================

def test_to_openai_tool_format():
    tool = to_openai_tool(RunBlastSkill())
    assert tool["type"] == "function"
    assert tool["function"]["name"] == "run_blast"
    assert "sequence" in tool["function"]["parameters"]["properties"]
    assert "sequence" in tool["function"]["parameters"]["required"]


# ============================================================
# ToolCall
# ============================================================

def test_tool_call_to_response():
    tc = ToolCall(action="run_blast", parameters={"sequence": "ATCG"})
    assert tc.action == "run_blast"
    assert tc.parameters["sequence"] == "ATCG"
    assert tc.requires_navigation is False
