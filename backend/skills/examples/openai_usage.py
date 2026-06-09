"""OpenAI Function Calling 演示。

让任何支持 OpenAI ChatCompletion 接口的 LLM 直接使用这些 skill。
"""
import asyncio
import json
import os

from openai import AsyncOpenAI

from genome_skills import SkillRegistry, ToolCall


async def main():
    # 1) 注册 skill
    registry = SkillRegistry.default()

    # 2) 初始化 OpenAI 客户端（兼容 NVIDIA / StepFun / OpenAI / 自家 LLM）
    client = AsyncOpenAI(
        api_key=os.getenv("LLM_API_KEY", "sk-xxx"),
        base_url=os.getenv("LLM_API_URL", "https://api.openai.com/v1"),
    )
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    # 3) 把 skill 转成 OpenAI tools 格式
    tools = registry.to_openai_tools()

    # 4) 调 LLM（自动用 function calling）
    user_query = "帮我 BLAST 比对这条序列 ATCGATCGATCG，evalue 设到 1e-5"
    response = await client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": user_query}],
        tools=tools,
        tool_choice="auto",
    )

    # 5) 解析 LLM 的 tool_call
    msg = response.choices[0].message
    if not msg.tool_calls:
        print(f"LLM 没用 tool_call，直接回答: {msg.content}")
        return

    tc = msg.tool_calls[0]
    tool_call = ToolCall(
        action=tc.function.name,
        parameters=json.loads(tc.function.arguments or "{}"),
    )
    print(f"LLM 选了 skill: {tool_call.action}")
    print(f"参数: {tool_call.parameters}")

    # 6) 执行 skill
    result = await registry.execute(tool_call)
    print(f"\n=== 执行结果 ===\n{result.to_response_dict()}")


if __name__ == "__main__":
    asyncio.run(main())
