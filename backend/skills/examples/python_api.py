"""Python API 演示：直接用 Python 调用 skill 库。"""
import asyncio
import os
import sys

# 让 examples/ 子目录也能 import 上级的 genome_skills
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from genome_skills import SkillRegistry, ToolCall


async def main():
    # 1) 注册全部 12 个 skill
    registry = SkillRegistry.default()
    print(f"注册 {len(registry)} 个 skill:")
    for s in registry.list_skills():
        print(f"  - {s.name}")

    # 2) 直接构造 ToolCall 并执行
    print("\n--- 测试 run_blast ---")
    tc = ToolCall(
        action="run_blast",
        parameters={"sequence": "ATCGATCGATCG", "evalue": 1e-5},
        user_facing_message="正在 BLAST 比对...",
        requires_navigation=True,
        navigation_path="/tools/blash",
    )
    result = await registry.execute(tc)
    print(f"success={result.success}, type={result.type}, message={result.message}")

    # 3) 批量执行
    print("\n--- 批量执行 3 个 skill ---")
    tcs = [
        ToolCall(action="search_ssr", parameters={"motif": "AT", "min_repeats": 10}),
        ToolCall(action="search_gene", parameters={"gene_id": "BpChr01G00001"}),
        ToolCall(action="get_species_info", parameters={"species_name": "构树"}),
    ]
    results = await registry.execute_many(tcs)
    for r in results:
        print(f"  {r.action:25s} | success={r.success} | {r.message}")

    # 4) 转 OpenAI tools 格式（喂给 ChatCompletion）
    print("\n--- OpenAI tools 格式（节选）---")
    tools = registry.to_openai_tools()
    print(f"共 {len(tools)} 个 tool")
    print(f"第一个 tool: {tools[0]['function']['name']}")


if __name__ == "__main__":
    asyncio.run(main())
