"""CLI 演示：在命令行里用 skill 库。

用法：
    python examples/cli_demo.py "帮我 BLAST 比对序列 ATCGATCG"
    python examples/cli_demo.py --list              # 列出所有 skill
    python examples/cli_demo.py --call run_blast '{"sequence": "ATCG"}'
"""
import argparse
import asyncio
import json
import os
import sys

# 让 import genome_skills 能找到
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from genome_skills import SkillRegistry, ToolCall, PromptSelector


class SimpleLLMClient:
    """CLI 演示用的简易 LLM 客户端。

    通过环境变量配置 OpenAI 兼容 API。
    """
    def __init__(self):
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(
            api_key=os.getenv("LLM_API_KEY", "sk-placeholder"),
            base_url=os.getenv("LLM_API_URL", "https://api.openai.com/v1"),
        )
        self.model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    async def chat(self, messages, **kwargs):
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            **kwargs,
        )
        return response.choices[0].message.content


async def cmd_list(registry: SkillRegistry):
    """列出所有 skill。"""
    print(f"注册 {len(registry)} 个 skill:\n")
    for i, s in enumerate(registry.list_skills(), 1):
        nav = f" → {s.navigation_path}" if s.requires_navigation else ""
        print(f"  {i:2d}. {s.name:30s} | {s.description}{nav}")
        params = list(s.parameters_schema.get("properties", {}).keys())
        print(f"      params: {params}")


async def cmd_call(registry: SkillRegistry, action: str, params_json: str):
    """直接调用某个 skill。"""
    params = json.loads(params_json) if params_json else {}
    tc = ToolCall(action=action, parameters=params)
    result = await registry.execute(tc)
    print(json.dumps(result.to_response_dict(), ensure_ascii=False, indent=2))


async def cmd_query(registry: SkillRegistry, query: str):
    """用 LLM 选 skill 并执行。"""
    if not os.getenv("LLM_API_KEY"):
        print("错误: 需要设置 LLM_API_KEY 环境变量")
        return
    selector = PromptSelector(SimpleLLMClient())
    tc = await selector.select(query, registry)
    if tc is None:
        print("LLM 没有选到合适的 skill")
        return
    print(f"LLM 选了: {tc.action}")
    print(f"参数: {json.dumps(tc.parameters, ensure_ascii=False, indent=2)}\n")
    result = await registry.execute(tc)
    print("=== 执行结果 ===")
    print(json.dumps(result.to_response_dict(), ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Broussonetia Skills CLI")
    parser.add_argument("query", nargs="?", help="用户 query（自然语言）")
    parser.add_argument("--list", action="store_true", help="列出所有 skill")
    parser.add_argument("--call", nargs=2, metavar=("ACTION", "PARAMS_JSON"),
                        help="直接调用 skill（PARAMS_JSON 是 JSON 字符串）")
    args = parser.parse_args()

    registry = SkillRegistry.default()

    if args.list:
        asyncio.run(cmd_list(registry))
    elif args.call:
        action, params = args.call
        asyncio.run(cmd_call(registry, action, params))
    elif args.query:
        asyncio.run(cmd_query(registry, args.query))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
