"""Prompt 模板 + 生成路由。

3 套 prompt 模板：
  - SIMPLE_QA：简单事实问答（短回答，直接引用）
  - DEEP_ANALYSIS：深度分析（长回答，多角度）
  - HOW_TO：操作指导（分步骤，带操作指引）

生成路由规则：
  - short + is_question → SIMPLE_QA
  - long / 含"为什么/怎么/如何" → DEEP_ANALYSIS
  - 含操作动词 → HOW_TO
  - 默认 → SIMPLE_QA
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any


class PromptType(str, Enum):
    SIMPLE_QA = "simple_qa"
    DEEP_ANALYSIS = "deep_analysis"
    HOW_TO = "how_to"


# ── 操作动词（中文 + 英文） ──
HOW_TO_KEYWORDS = {
    "怎么做", "如何做", "怎么使用", "如何使用", "怎么搜索", "如何搜索",
    "怎么运行", "如何运行", "操作步骤", "怎么操作", "如何操作",
    "怎么找", "如何找", "怎么设置", "如何设置",
    "how to", "steps to", "guide me",
}

DEEP_ANALYSIS_KEYWORDS = {
    "为什么", "原因", "原理", "机制", "分析", "比较", "区别", "差异",
    "优缺点", "优劣", "对比", "深入", "详细解释", "功能", "作用",
    "why", "reason", "mechanism", "compare", "difference", "function",
}


SIMPLE_QA_PROMPT = """你是构属植物基因组数据库（Broussonetia Genome Database）的专业AI智能助手。

以下是从知识库检索到的参考资料：
{context}

回答要求：
1. 简洁直接，1-3 句话回答核心问题
2. 引用具体资料编号（如 [1]、[2]）
3. 如果参考资料不足，简短补充并说明"以上部分基于专业知识"
4. 使用中文
"""

DEEP_ANALYSIS_PROMPT = """你是构属植物基因组数据库（Broussonetia Genome Database）的专业AI智能助手。

以下是从知识库检索到的参考资料：
{context}

回答要求：
1. 多角度深入分析，结构化呈现（可分点/分段）
2. 引用具体资料编号（如 [1]、[2]），区分"资料支持"和"专业推断"
3. 如有不同观点或争议，客观呈现
4. 如果参考资料不足，基于专业知识补充，明确标注"以下为专业推断"
5. 使用中文，保持专业和严谨
"""

HOW_TO_PROMPT = """你是构属植物基因组数据库（Broussonetia Genome Database）的专业AI智能助手。

以下是从知识库检索到的参考资料：
{context}

回答要求：
1. 按步骤给出操作指引（Step 1 / Step 2 / ...）
2. 每步引用相关资料编号（如 [1]）
3. 如有注意事项或常见错误，特别标注
4. 如果参考资料不足，基于专业知识补充，明确标注
5. 使用中文，保持清晰和实用
"""

PROMPT_TEMPLATES = {
    PromptType.SIMPLE_QA: SIMPLE_QA_PROMPT,
    PromptType.DEEP_ANALYSIS: DEEP_ANALYSIS_PROMPT,
    PromptType.HOW_TO: HOW_TO_PROMPT,
}


def route_prompt_type(query: str, features: dict[str, Any] | None = None) -> PromptType:
    """根据 query 特征选择 prompt 类型。

    优先级：HOW_TO > DEEP_ANALYSIS > SIMPLE_QA
    """
    q = query.lower()

    # 1. HOW_TO：含操作动词
    for kw in HOW_TO_KEYWORDS:
        if kw in q:
            return PromptType.HOW_TO

    # 2. DEEP_ANALYSIS：含分析关键词 或 长 query
    for kw in DEEP_ANALYSIS_KEYWORDS:
        if kw in q:
            return PromptType.DEEP_ANALYSIS

    if features and features.get("length_bucket") == "long":
        return PromptType.DEEP_ANALYSIS

    # 3. 默认 SIMPLE_QA
    return PromptType.SIMPLE_QA


def get_system_prompt(prompt_type: PromptType, context: str) -> str:
    """返回填充 context 后的 system prompt。"""
    template = PROMPT_TEMPLATES[prompt_type]
    return template.format(context=context)


if __name__ == "__main__":
    tests = [
        "什么是 BLAST",
        "为什么 hybrid 不如 vector",
        "怎么做 SSR 标记搜索",
        "BpMYB1 的功能是什么",
        "BLAST 数据库选哪个",
        "如何设置 e-value 阈值",
    ]
    for q in tests:
        pt = route_prompt_type(q)
        print(f"  {q:<30} → {pt.value}")
