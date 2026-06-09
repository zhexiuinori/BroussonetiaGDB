"""测试 minimaxai/minimax-m2.7 对 OpenAI Function Calling 的支持。

背景：项目 LLM 从 StepFun 切换到 NVIDIA 提供的 minimaxai/minimax-m2.7。
目的：验证该模型能否正确：
  1) 接受 tools 列表
  2) 输出 message.tool_calls
  3) 处理多轮 FC（assistant 含 tool_calls → tool 角色消息 → 二次 LLM）

用法：
    env -u PYTHONPATH \\
        /home/packages/miniconda3/envs/mineru_env/bin/python \\
        backend/scripts/test_minimax_tools.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys


def _load_dotenv() -> None:
    """从 .env 文件加载 LLM_API_KEY / LLM_API_URL / LLM_MODEL（python-dotenv 替代）。"""
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


def _mask_key(key: str) -> str:
    """打码 API key，避免输出到日志泄露。"""
    if not key or len(key) < 12:
        return "<empty>"
    return f"{key[:8]}***{key[-4:]}"


async def main() -> int:
    # ── 1) 准备 LLM 客户端 ───────────────────────────────────
    from openai import AsyncOpenAI

    api_key = os.getenv("LLM_API_KEY", "")
    base_url = os.getenv("LLM_API_URL", "https://integrate.api.nvidia.com/v1")
    model = os.getenv("LLM_MODEL", "minimaxai/minimax-m2.7")

    if not api_key:
        print("ERROR: LLM_API_KEY not set in env (.env not loaded?).", file=sys.stderr)
        return 1

    print("=" * 60)
    print("minimaxai/minimax-m2.7 Function Calling 探针")
    print("=" * 60)
    print(f"base_url: {base_url}")
    print(f"model:    {model}")
    print(f"api_key:  {_mask_key(api_key)}")
    print()

    # ── 2) 注册 12 个 skill ──────────────────────────────────
    # genome_skills 内部是 pydantic + abc，从 PYTHONPATH 导入
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills"))
    from genome_skills import SkillRegistry, ToolCall
    from genome_skills.openai_adapter import parse_openai_tool_call

    registry = SkillRegistry.default()
    tools = registry.to_openai_tools()

    print(f"已注册 {len(registry)} 个 skill:")
    for s in registry.list_skills():
        print(f"  - {s.name:30s} | {s.description[:60]}")
    print(f"\n转成 OpenAI tools: {len(tools)} 条")
    print()

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    # ── 3) 测试 1：单轮 FC ───────────────────────────────────
    user_query = "帮我 BLAST 比对这条序列 ATCGATCGATCGATCGATCGATCG，e-value 设 1e-5"
    print("=" * 60)
    print("【测试 1】单轮 FC（user + tools → LLM）")
    print("=" * 60)
    print(f"User: {user_query}")

    try:
        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": user_query}],
            tools=tools,
            tool_choice="auto",
        )
    except Exception as e:
        print(f"❌ LLM 请求失败: {type(e).__name__}: {e}")
        return 2

    msg = response.choices[0].message
    print(f"\nLLM content: {msg.content!r}")
    print(f"LLM tool_calls: {msg.tool_calls}")

    if not msg.tool_calls:
        print("\n⚠️ 模型没出 tool_calls，FC 不工作（或 query 没命中工具意图）")
        return 3

    tc = msg.tool_calls[0]
    print(f"\n  → action = {tc.function.name}")
    print(f"  → arguments = {tc.function.arguments}")

    # ── 4) 测试 2：执行 skill ─────────────────────────────────
    print("\n" + "=" * 60)
    print("【测试 2】执行 skill")
    print("=" * 60)

    try:
        tc_dict = parse_openai_tool_call(tc)
        tool_call = ToolCall(action=tc_dict["action"], parameters=tc_dict["parameters"])
        result = await registry.execute(tool_call)
    except Exception as e:
        print(f"❌ skill 执行失败: {type(e).__name__}: {e}")
        return 4

    print(f"action   = {result.action}")
    print(f"success  = {result.success}")
    print(f"message  = {result.message}")
    print(f"data (前 500 字): {json.dumps(result.data, ensure_ascii=False)[:500]}")

    # ── 5) 测试 3：多轮 FC（tool 角色塞回 messages）────────────
    print("\n" + "=" * 60)
    print("【测试 3】多轮 FC（assistant 完整 + tool 消息 → 二次 LLM）")
    print("=" * 60)

    try:
        # 必须把 assistant 完整消息（含 tool_calls 字段）回传
        msgs2 = [
            {"role": "user", "content": user_query},
            msg,  # 完整 assistant message，含 tool_calls
            {
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result.data, ensure_ascii=False, default=str),
            },
        ]
        r2 = await client.chat.completions.create(
            model=model,
            messages=msgs2,
            tools=tools,
            tool_choice="auto",
        )
    except Exception as e:
        print(f"❌ 二次 LLM 请求失败: {type(e).__name__}: {e}")
        return 5

    msg2 = r2.choices[0].message
    print(f"\n二次 LLM content (前 500 字): {(msg2.content or '')[:500]}")
    print(f"二次 LLM tool_calls: {msg2.tool_calls}")

    # ── 6) 总结 ──────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("【总结】")
    print("=" * 60)
    print(f"  1) 单轮 FC:     {'✅ 通过' if msg.tool_calls else '❌ 失败'}")
    print(f"  2) 执行 skill:  {'✅ 通过' if result.success else '⚠️ 失败但未阻塞'}")
    print(f"  3) 多轮 FC:     {'✅ 通过（' + ('有内容' if msg2.content else '无内容') + '）' if r2.choices else '❌ 失败'}")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
