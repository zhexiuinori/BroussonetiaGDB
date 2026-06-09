"""Pipeline v2 —— 6 阶段架构（意图分类 → 数据准备 → 语言生成）。

设计原则：
  1) 检索层（含工具执行 + 文献检索）把数据备齐
  2) 生成层只负责组织语言

阶段 ① 用户输入
阶段 ② LLM 意图识别 → 3 分类（知识/工具/混合）
阶段 ③ 路由分支（按意图）
阶段 ④ 并行执行（工具链串行 + 文献检索并行；混合型）
阶段 ⑤ Context 组装（系统提示 + 压缩记忆 + 工具结果 + 检索文献 + 最近对话）
阶段 ⑥ 相关性评估（最多 3 轮补搜）→ 生成答案

与 v1（pipeline.py）并存：v1 走 rag_query()，v2 走 rag_query_v2()。
"""
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass, field
from typing import Any

from openai import OpenAI

from config import settings


# ════════════════════════════════════════════════════════════════════
# 数据结构
# ════════════════════════════════════════════════════════════════════


class IntentType(str):
    KNOWLEDGE = "knowledge"        # 纯知识问答
    TOOL = "tool"                  # 纯工具调用
    HYBRID = "hybrid"              # 混合型：知识 + 工具


@dataclass
class IntentResult:
    intent: str                     # IntentType.*
    confidence: float               # 0-1
    reason: str = ""


@dataclass
class ToolTask:
    """LLM 规划输出的一个工具子任务。"""
    step_id: int
    action: str                     # skill 名
    parameters: dict                # 解析后的参数
    depends_on: list[int] = field(default_factory=list)   # 依赖的 step_id


@dataclass
class RetrievalTask:
    """文献检索子任务（可并行）。"""
    query: str                      # 子查询（可能由 LLM 改写）
    top_k: int = 5
    use_rerank: bool = True


@dataclass
class ExecutionPlan:
    """LLM 生成的结构化执行计划（混合型）。"""
    tool_tasks: list[ToolTask] = field(default_factory=list)
    retrieval_tasks: list[RetrievalTask] = field(default_factory=list)
    raw: str = ""                   # 原始 LLM 输出，便于调试


@dataclass
class PreparedContext:
    """阶段 ⑤ 组装好的 context，准备送给 LLM 生成答案。"""
    system_prompt: str
    memory_summary: str
    tool_results: list[dict]        # [{"action": ..., "data": ...}, ...]
    retrieved_docs: list[dict]
    recent_dialogue: list[dict]     # user/assistant 原文


# ════════════════════════════════════════════════════════════════════
# LLM 客户端（单例）
# ════════════════════════════════════════════════════════════════════

_llm_client: OpenAI | None = None


def _get_llm() -> OpenAI:
    global _llm_client
    if _llm_client is None:
        _llm_client = OpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_URL.replace("/chat/completions", "").replace("/v1/chat/completions", "/v1"),
        )
    return _llm_client


def _llm_json(prompt: str, system: str = "", max_tokens: int = 500) -> dict:
    """调一次 LLM，强制返回 JSON。"""
    client = _get_llm()
    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        response_format={"type": "json_object"},
        temperature=0,
        max_tokens=max_tokens,
    )
    text = response.choices[0].message.content
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"_raw": text, "_error": "json_decode_failed"}


# ════════════════════════════════════════════════════════════════════
# 阶段 ② LLM 意图识别
# ════════════════════════════════════════════════════════════════════

INTENT_SYSTEM = """你是查询意图分类器。分析用户问题，输出严格 JSON：
{
  "intent": "knowledge" | "tool" | "hybrid",
  "confidence": 0.0-1.0,
  "reason": "一句话说明分类理由"
}

分类标准：
- knowledge：纯知识问答，只需要在文档库中检索文献（如"什么是 SSR"、"BpMYB1 的功能"）
- tool：纯工具调用，需要执行某个具体操作（如"帮我 BLAST 比对 ATCG"、"查询物种信息"）
- hybrid：既需要知识检索，也需要工具调用（如"用 BLAST 找出 BpMYB1 同源基因并解释功能"）
"""


def stage2_intent_classify(query: str) -> IntentResult:
    """阶段 ② LLM 意图识别。"""
    data = _llm_json(query, system=INTENT_SYSTEM, max_tokens=200)
    return IntentResult(
        intent=data.get("intent", "knowledge"),
        confidence=float(data.get("confidence", 0.0)),
        reason=data.get("reason", ""),
    )


# ════════════════════════════════════════════════════════════════════
# 阶段 ③ 路由分支
# ════════════════════════════════════════════════════════════════════

def stage3_route(intent: IntentResult, query: str) -> str:
    """阶段 ③ 根据意图路由到不同分支，返回分支名。"""
    if intent.confidence < 0.6:
        # 低置信度默认走混合（保守）
        return "hybrid"
    return intent.intent


# ════════════════════════════════════════════════════════════════════
# 阶段 ④ 混合型：LLM 规划 + 工具/检索执行
# ════════════════════════════════════════════════════════════════════

PLAN_SYSTEM = """你是执行计划生成器。分析用户问题，输出结构化 JSON 计划：
{
  "tool_tasks": [
    {"step_id": 0, "action": "<skill名>", "parameters_hint": "参数提示", "depends_on": []},
    ...
  ],
  "retrieval_tasks": [
    {"query": "<子查询>", "top_k": 5, "use_rerank": true}
  ]
}

可选 skill（action 名）：run_blast, search_ssr, search_gene, run_de_analysis,
  get_species_info, get_sample_info, run_synteny_analysis, run_network_analysis,
  query_genotyping, analyze_transferability, navigate_genome_browser, chat_only

规则：
1. 工具链按"先查后处理"组织，depends_on 标依赖的 step_id
2. 文献检索任务可并行（每个子查询独立一条）
3. 没有工具就不填 tool_tasks，没有文献就不填 retrieval_tasks
4. 保持最小计划——只填真正需要的
"""


def stage4a_plan_hybrid(query: str, available_tools: list[str]) -> ExecutionPlan:
    """阶段 ④a 混合型：LLM 生成执行计划。"""
    sys_prompt = PLAN_SYSTEM + f"\n当前可用 skills: {available_tools}"
    data = _llm_json(query, system=sys_prompt, max_tokens=1500)

    tool_tasks = [
        ToolTask(
            step_id=t.get("step_id", idx),
            action=t.get("action", "chat_only"),
            parameters=t.get("parameters", {}),  # 注意：plan 阶段 LLM 只给 hint，详细参数走 ④b
            depends_on=t.get("depends_on", []),
        )
        for idx, t in enumerate(data.get("tool_tasks", []))
    ]
    retrieval_tasks = [
        RetrievalTask(
            query=r.get("query", query),
            top_k=r.get("top_k", 5),
            use_rerank=r.get("use_rerank", True),
        )
        for r in data.get("retrieval_tasks", [])
    ]
    return ExecutionPlan(
        tool_tasks=tool_tasks,
        retrieval_tasks=retrieval_tasks,
        raw=json.dumps(data, ensure_ascii=False),
    )


def stage4b_resolve_tool_params(
    plan: ExecutionPlan,
    query: str,
    registry: Any,
) -> ExecutionPlan:
    """阶段 ④b 查工具库（registry 拿 schema）+ LLM 补全参数。"""
    if not plan.tool_tasks:
        return plan

    # 查工具库：拿每个 action 的 parameters_schema
    schema_snippets: list[str] = []
    for t in plan.tool_tasks:
        skill = registry.get(t.action) if hasattr(registry, "get") else None
        if skill is None:
            continue
        schema_snippets.append(
            f"- {t.action}: {skill.description}\n  params: {json.dumps(skill.parameters_schema, ensure_ascii=False)}"
        )

    # LLM 补全参数（按 plan 里的 hint 推断实际值）
    if not schema_snippets:
        return plan
    prompt = f"""用户问题：{query}

现有计划（带 parameters_hint）：
{json.dumps([t.__dict__ for t in plan.tool_tasks], ensure_ascii=False, indent=2)}

可用 skill 及其参数 schema：
{chr(10).join(schema_snippets)}

请输出严格 JSON，按原 step_id 顺序，每个 tool_task 补全 parameters（按 schema）：
{{"tool_tasks": [...]}}"""
    data = _llm_json(prompt, system="你是参数补全器。按 JSON schema 严格补全，缺值用 null。", max_tokens=2000)
    resolved = {
        t["step_id"]: t.get("parameters", {})
        for t in data.get("tool_tasks", [])
    }
    for t in plan.tool_tasks:
        if t.step_id in resolved:
            t.parameters = resolved[t.step_id]
    return plan


async def stage4c_execute(
    plan: ExecutionPlan,
    registry: Any,
    retriever_fn: Any,
) -> tuple[list[dict], list[dict]]:
    """阶段 ④c 并行/串行执行。

    Args:
        retriever_fn: retrieve() 函数（rag.retriever.retrieve），签名接受关键字参数。

    返回 (tool_results, retrieved_docs)：
      - tool_results:  [{"step_id", "action", "data", "success"}, ...]
      - retrieved_docs: 来自 retriever 的文档列表
    """
    # ── 文献检索：所有 retrieval_tasks 并行 ──
    retrieved_docs: list[dict] = []
    if plan.retrieval_tasks:
        results = await asyncio.gather(*[
            asyncio.to_thread(
                retriever_fn,
                rt.query,
                top_k=rt.top_k,
                use_hybrid=True,
                use_rerank=rt.use_rerank,
                query_feature_routing=True,
            )
            for rt in plan.retrieval_tasks
        ])
        for docs in results:
            retrieved_docs.extend(docs)
        # 去重（按 content 哈希）
        seen = set()
        unique = []
        for d in retrieved_docs:
            key = hash(d.get("content", ""))
            if key in seen:
                continue
            seen.add(key)
            unique.append(d)
        retrieved_docs = unique

    # ── 工具链：按 depends_on 拓扑排序 + 分层并发执行 ──
    tool_results: list[dict] = []
    if plan.tool_tasks:
        from genome_skills import ToolCall as _ToolCall

        completed: dict[int, dict] = {}

        def _deps_ready(task: ToolTask) -> bool:
            return all(d in completed for d in task.depends_on)

        # 简单迭代：每轮找可执行的（无依赖或依赖已完成），并发跑这一轮
        remaining = list(plan.tool_tasks)
        while remaining:
            ready = [t for t in remaining if _deps_ready(t)]
            if not ready:
                # 死锁保护：剩下的都强制可执行
                ready = remaining
            # Bug #5 修复：把 ToolTask 转成 ToolCall 再传给 registry.execute
            tc_list = [
                _ToolCall(action=t.action, parameters=t.parameters)
                for t in ready
            ]
            results = await asyncio.gather(*[
                registry.execute(tc) for tc in tc_list
            ], return_exceptions=True)
            for t, tc, r in zip(ready, tc_list, results):
                if isinstance(r, Exception):
                    tool_results.append({
                        "step_id": t.step_id,
                        "action": t.action,
                        "success": False,
                        "data": {},
                        "error": str(r),
                    })
                else:
                    tool_results.append({
                        "step_id": t.step_id,
                        "action": r.action,
                        "success": r.success,
                        "data": r.data,
                        "navigation": getattr(r, "navigation", None),
                    })
                    completed[t.step_id] = r.data
            remaining = [t for t in remaining if t not in ready]
        # 按 step_id 排序
        tool_results.sort(key=lambda x: x["step_id"])

    return tool_results, retrieved_docs


# ════════════════════════════════════════════════════════════════════
# 阶段 ⑤ Context 组装
# ════════════════════════════════════════════════════════════════════

def stage5_assemble_context(
    query: str,
    intent: IntentResult,
    tool_results: list[dict],
    retrieved_docs: list[dict],
    history: list[dict] | None = None,
    memory_summary: str = "",
) -> PreparedContext:
    """阶段 ⑤ Context 组装：5 部分结构化拼接。"""
    from rag.context_builder import format_context_with_citations

    system_prompt = (
        f"你是构属植物基因组数据库（Broussonetia Genome Database）的专业AI智能助手。"
        f"当前用户意图：{intent.intent}（置信度 {intent.confidence:.2f}）\n"
        f"分类理由：{intent.reason}\n\n"
        "请基于以下【工具结果】和【检索文献】综合回答用户问题。"
        "强制使用 [1][2][3] 引用编号，引用必须来自检索文献。"
    )

    # 工具结果部分
    tool_block = ""
    if tool_results:
        lines = ["【工具结果】"]
        for r in tool_results:
            lines.append(f"- {r['action']} (success={r['success']}): {json.dumps(r.get('data', {}), ensure_ascii=False)[:500]}")
        tool_block = "\n".join(lines)

    # 检索文献部分
    doc_block = format_context_with_citations(retrieved_docs) if retrieved_docs else ""

    # 最近对话
    recent = [m for m in (history or []) if m.get("role") in ("user", "assistant")][-10:]

    # 合并到 system_prompt
    full_system = system_prompt
    if memory_summary:
        full_system += f"\n\n【历史对话摘要】\n{memory_summary}"
    if tool_block:
        full_system += f"\n\n{tool_block}"
    if doc_block:
        full_system += f"\n\n{doc_block}"

    return PreparedContext(
        system_prompt=full_system,
        memory_summary=memory_summary,
        tool_results=tool_results,
        retrieved_docs=retrieved_docs,
        recent_dialogue=recent,
    )


# ════════════════════════════════════════════════════════════════════
# 阶段 ⑥ 相关性评估 + 生成
# ════════════════════════════════════════════════════════════════════

def stage6_relevance_check(ctx: PreparedContext, query: str, max_rounds: int = 3) -> tuple[bool, str]:
    """阶段 ⑥ 相关性评估：判断 context 是否足够回答问题。最多 3 轮补搜。

    返回 (sufficient, feedback)。sufficient=True 表示可直接生成。
    """
    data = _llm_json(
        f"用户问题：{query}\n\n当前 context 包含 {len(ctx.retrieved_docs)} 篇检索文献，{len(ctx.tool_results)} 个工具结果。"
        f"\n\n请评估：当前 context 是否足够直接、准确地回答用户问题？"
        f"输出 JSON：{{\"sufficient\": true/false, \"feedback\": \"如果不充分，缺什么/需要补什么\"}}",
        system="你是相关性评估器。判断标准：是否缺关键事实、缺关键参数、缺工具结果。",
        max_tokens=300,
    )
    sufficient = bool(data.get("sufficient", True))
    feedback = data.get("feedback", "")
    return sufficient, feedback


def stage6_generate(ctx: PreparedContext, query: str) -> str:
    """阶段 ⑥ 生成答案：LLM 只管组织语言。"""
    from rag.context_builder import build_messages

    client = _get_llm()
    messages = build_messages(
        system_prompt=ctx.system_prompt,
        query=query,
        history=ctx.recent_dialogue,
    )

    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        temperature=0.3,
        max_tokens=2000,
    )
    return response.choices[0].message.content


# ════════════════════════════════════════════════════════════════════
# 主入口：rag_query_v2
# ════════════════════════════════════════════════════════════════════

async def rag_query_v2(
    query: str,
    history: list[dict] | None = None,
    session_id: str | None = None,
    top_k: int = 5,
) -> dict:
    """Pipeline v2 主入口：6 阶段架构（async，在 FastAPI 事件循环内调用）。

    Returns:
        {
          "answer": str,
          "intent": str,
          "confidence": float,
          "tool_results": [...],
          "retrieved_count": int,
          "retrieval_mode": "v2_6stage",
          "plan": dict | None,
        }
    """
    # ── 阶段 ① 用户输入（query 已在参数里）──
    # ── 阶段 ② 意图识别 ──
    intent = stage2_intent_classify(query)

    # ── 阶段 ③ 路由 ──
    branch = stage3_route(intent, query)

    # ── 阶段 ④ 执行 ──
    tool_results: list[dict] = []
    retrieved_docs: list[dict] = []
    plan_dict: dict | None = None

    if branch == "knowledge":
        from rag.retriever import retrieve
        retrieved_docs = await asyncio.to_thread(
            retrieve, query, top_k=top_k, use_hybrid=True, use_rerank=True,
            query_feature_routing=True,
        )

    elif branch == "tool":
        from skills.genome_skills import SkillRegistry
        registry = SkillRegistry.default()
        tools_schema = [s.name for s in registry.list_skills()]
        plan = stage4a_plan_hybrid(query, tools_schema)
        plan = stage4b_resolve_tool_params(plan, query, registry)
        tool_results, retrieved_docs = await stage4c_execute(plan, registry, _dummy_retriever)
        plan_dict = {"tool_tasks": [t.__dict__ for t in plan.tool_tasks]}

    else:  # hybrid
        from rag.retriever import retrieve
        from skills.genome_skills import SkillRegistry
        registry = SkillRegistry.default()
        tools_schema = [s.name for s in registry.list_skills()]

        plan = stage4a_plan_hybrid(query, tools_schema)
        plan = stage4b_resolve_tool_params(plan, query, registry)
        tool_results, retrieved_docs = await stage4c_execute(plan, registry, retrieve)
        plan_dict = {
            "tool_tasks": [t.__dict__ for t in plan.tool_tasks],
            "retrieval_tasks": [r.__dict__ for r in plan.retrieval_tasks],
        }

    # ── 阶段 ⑤ Context 组装 ──
    memory_summary = ""
    if session_id:
        try:
            from rag.chat_store import build_context_messages
            ctx_msgs = build_context_messages(session_id, keep_recent=20)
            for m in ctx_msgs:
                if m.get("role") == "system":
                    memory_summary = m.get("content", "")
                    break
        except Exception:
            pass

    ctx = stage5_assemble_context(
        query=query, intent=intent, tool_results=tool_results,
        retrieved_docs=retrieved_docs, history=history, memory_summary=memory_summary,
    )

    # ── 阶段 ⑥ 相关性评估（最多 3 轮补搜）──
    rounds_used = 1
    for round_idx in range(3):
        sufficient, feedback = stage6_relevance_check(ctx, query)
        rounds_used = round_idx + 1
        if sufficient:
            break
        # 不充分：补搜一次（用 feedback 改写 query）
        from rag.retriever import retrieve
        more_docs = await asyncio.to_thread(
            retrieve, feedback or query, top_k=top_k, use_hybrid=True, use_rerank=True,
            query_feature_routing=True,
        )
        ctx.retrieved_docs.extend(more_docs)
        ctx.retrieved_docs = list({hash(d.get("content", "")): d for d in ctx.retrieved_docs}.values())
        # 重新组装 system_prompt
        ctx = stage5_assemble_context(
            query=query, intent=intent, tool_results=tool_results,
            retrieved_docs=ctx.retrieved_docs, history=history, memory_summary=memory_summary,
        )

    # ── 阶段 ⑥ 生成答案 ──
    answer = stage6_generate(ctx, query)

    return {
        "answer": answer,
        "intent": intent.intent,
        "confidence": intent.confidence,
        "tool_results": tool_results,
        "retrieved_count": len(retrieved_docs),
        "retrieval_mode": "v2_6stage",
        "plan": plan_dict,
        "rounds_used": rounds_used,
    }


def _dummy_retriever(query: str, top_k: int = 5, use_rerank: bool = True) -> list[dict]:
    """纯工具调用分支的占位 retriever（不实际检索）。"""
    return []
