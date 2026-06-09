"""Broussonetia Genome Database Skills —— 通用可复用的工具集。

## 一句话介绍
把 12 个原本写在 Node.js 里的"调用工具"（action）抽出成独立的 Python Skill 包，
标准 BaseSkill 接口 + JSON Schema 参数 + SkillRegistry 注册中心，
可被任何 LLM 应用（OpenAI Function Calling / 自家 LLM）直接调用。

## 5 秒上手
```python
from genome_skills import SkillRegistry, PromptSelector

registry = SkillRegistry.default()                # 注册全部 12 个
result = await registry.execute(tool_call)         # 直接执行
```

## OpenAI Function Calling
```python
tools = registry.to_openai_tools()                 # 一键转 OpenAI 格式
response = await openai.chat(query, tools=tools)   # 喂给 ChatCompletion
```
"""
from .base import BaseSkill, SkillResult, ToolCall, SkillError, UnknownSkillError
from .registry import SkillRegistry
from .openai_adapter import to_openai_tool, to_openai_tools
from .selector import LLMClient, PromptSelector, OpenAISelector

__version__ = "0.1.0"
__all__ = [
    "BaseSkill",
    "SkillResult",
    "ToolCall",
    "SkillError",
    "UnknownSkillError",
    "SkillRegistry",
    "to_openai_tool",
    "to_openai_tools",
    "LLMClient",
    "PromptSelector",
    "OpenAISelector",
    "__version__",
]
