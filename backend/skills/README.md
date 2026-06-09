# Genome Skills

> 构属植物基因组数据库的 12 个通用工具集 —— 独立 Python 包，可被任何 LLM 应用复用。

## 🎯 一句话介绍

把原本写在 Node.js `actionExecutor.js` 里的 12 个工具（BLAST、SSR、DE 分析、基因组浏览、基因查询、物种信息、样本信息、共线性、网络分析、基因分型、跨物种可转移性、纯聊天）抽出成 **标准 Python Skill 包**，符合 OpenAI Function Calling 规范，可被任何 LLM 应用直接调用。

## ✨ 5 大特性

| 特性 | 说明 |
|---|---|
| **标准接口** | `BaseSkill` 基类 + `JSON Schema` 参数 + `ToolCall` 数据模型 |
| **统一注册** | `SkillRegistry` 管理所有 skill，支持注册/查询/批量执行 |
| **OpenAI 兼容** | `to_openai_tools()` 一键转 OpenAI Function Calling 格式 |
| **可独立打包** | `pyproject.toml` 支持 `pip install` |
| **可独立运行** | Python API / OpenAI Function Calling / CLI / FastAPI HTTP 四种使用方式 |

## 📦 安装

```bash
# 基础安装（仅核心）
pip install -e .

# 完整安装（含 OpenAI + FastAPI + 测试）
pip install -e ".[all]"
```

## 🚀 5 秒上手

```python
import asyncio
from genome_skills import SkillRegistry, ToolCall

async def main():
    registry = SkillRegistry.default()       # 注册全部 12 个 skill
    tc = ToolCall(
        action="run_blast",
        parameters={"sequence": "ATCGATCGATCG", "evalue": 1e-5},
    )
    result = await registry.execute(tc)
    print(result.to_response_dict())

asyncio.run(main())
```

输出：

```python
{
  "success": True,
  "action": "run_blast",
  "type": "blast_results",
  "data": {
    "type": "blast_results",
    "total_hits": 0,
    "input": {"sequence_length": 12, "evalue": 1e-05, ...},
    "message": "BLAST 分析功能待接入实际 BLAST 服务"
  },
  ...
}
```

## 🔌 4 种使用方式

### 1️⃣ Python API（最基础）

```python
from genome_skills import SkillRegistry, ToolCall

registry = SkillRegistry.default()
# 直接执行
result = await registry.execute(ToolCall(action="search_ssr", parameters={"motif": "AT"}))
# 批量执行
results = await registry.execute_many([tc1, tc2, tc3])
```

### 2️⃣ OpenAI Function Calling（最标准）

```python
from openai import AsyncOpenAI
from genome_skills import SkillRegistry, ToolCall
import json

registry = SkillRegistry.default()
client = AsyncOpenAI()

response = await client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "帮我 BLAST 比对 ATCG"}],
    tools=registry.to_openai_tools(),       # 一键转 OpenAI 格式
    tool_choice="auto",
)

# 解析 tool_call
tc = response.choices[0].message.tool_calls[0]
tool_call = ToolCall(
    action=tc.function.name,
    parameters=json.loads(tc.function.arguments),
)
result = await registry.execute(tool_call)
```

### 3️⃣ CLI 演示（最直观）

```bash
# 列出所有 skill
python examples/cli_demo.py --list

# 直接调用
python examples/cli_demo.py --call run_blast '{"sequence": "ATCGATCG"}'

# 用 LLM 选 skill 并执行
python examples/cli_demo.py "帮我找 AT 重复 15 次的 SSR 标记"
```

### 4️⃣ FastAPI HTTP（最工程化）

```bash
uvicorn examples.fastapi_server:app --reload --port 8001
```

接口：
- `GET  /skills` — 列出所有 skill
- `POST /skills/{name}/execute` — 直接执行 skill
- `POST /chat` — 用 LLM 选 skill 并执行

## 📚 12 个内置 Skill

| # | name | description | navigation |
|---|---|---|---|
| 1 | `run_blast` | BLAST 序列比对 | `/tools/blash` |
| 2 | `search_ssr` | SSR 标记搜索 | `/tools/ssrfinder` |
| 3 | `run_de_analysis` | 差异表达分析 | `/tools/de` |
| 4 | `navigate_genome_browser` | 基因组浏览器导航 | `/tools/jbrowse` |
| 5 | `search_gene` | 基因信息查询 | `/Search` |
| 6 | `get_species_info` | 物种信息查询 | `/Genomes` |
| 7 | `get_sample_info` | 样本数据查询 | `/Search` |
| 8 | `run_synteny_analysis` | 共线性分析 | `/tools/synteny` |
| 9 | `run_network_analysis` | 网络分析 | `/Network` |
| 10 | `query_genotyping` | 基因分型数据查询 | `/tools/genotyping` |
| 11 | `analyze_transferability` | 跨物种可转移性 | `/tools/transferability` |
| 12 | `chat_only` | 普通对话（fallback）| - |

## 🏗️ 架构

```
┌──────────────────────────────────────────────┐
│            SkillRegistry (12 个)              │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │ run_blast│ │search_ssr│ │ run_de_  │ ...  │
│  └─────┬────┘ └─────┬────┘ └─────┬────┘      │
│        │            │            │            │
│        ▼            ▼            ▼            │
│    BaseSkill.run(params) → dict (统一接口)   │
└──────────────┬───────────────────────────────┘
               │
   ┌───────────┼───────────┬──────────────┐
   ▼           ▼           ▼              ▼
Python API  OpenAI FC    CLI Demo     FastAPI
                         (stdio)      (HTTP)
```

## 🧪 测试

```bash
pip install -e ".[test]"
pytest
```

## 📁 目录结构

```
skills/
├── pyproject.toml                # 独立可打包
├── README.md                     # 本文档
├── genome_skills/
│   ├── __init__.py               # 暴露 API
│   ├── base.py                   # BaseSkill + ToolCall + SkillResult
│   ├── registry.py               # SkillRegistry
│   ├── selector.py               # LLM 工具选择器
│   ├── openai_adapter.py         # OpenAI 格式转换
│   ├── all_skills.py             # 12 个 skill 统一注册
│   ├── run_blast.py              # 12 个具体 skill
│   ├── search_ssr.py
│   └── ...
├── tests/
│   ├── conftest.py
│   └── test_skills.py            # pytest 单测
└── examples/
    ├── python_api.py             # Python API 演示
    ├── openai_usage.py           # OpenAI Function Calling
    ├── cli_demo.py               # CLI 演示
    └── fastapi_server.py         # FastAPI HTTP 演示
```

## 💡 面试要点（自检清单）

- [x] 标准 BaseSkill 抽象类设计（展示面向对象能力）
- [x] Pydantic 数据模型 + JSON Schema 参数（展示类型系统）
- [x] 12 个 skill 拆分到独立文件（展示模块化）
- [x] SkillRegistry 注册中心模式（展示设计模式）
- [x] OpenAI Function Calling 适配（展示业界标准）
- [x] async/await 全异步（展示异步编程）
- [x] 4 种使用方式（展示多场景适配能力）
- [x] pyproject.toml 独立打包（展示工程化能力）
- [x] pytest 单测覆盖（展示测试意识）
- [x] 详细的 docstring 和 README（展示文档能力）

## 📜 License

MIT
