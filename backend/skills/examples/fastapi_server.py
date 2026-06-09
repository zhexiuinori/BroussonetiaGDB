"""FastAPI 演示：把 skill 包成 HTTP 接口。

启动：
    uvicorn examples.fastapi_server:app --reload --port 8001

接口：
    GET  /skills                  列出所有 skill
    POST /skills/{name}/execute   执行指定 skill
    POST /chat                    用 LLM 选 skill 并执行（auto-routing）
"""
import os
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from genome_skills import SkillRegistry, ToolCall, PromptSelector

app = FastAPI(title="Genome Skills API", version="0.1.0")
registry = SkillRegistry.default()


class ExecuteRequest(BaseModel):
    parameters: dict[str, Any] = {}


class ExecuteResponse(BaseModel):
    success: bool
    action: str
    type: str = ""
    data: dict[str, Any] = {}
    message: str = ""
    error: str = ""


class ChatRequest(BaseModel):
    query: str


@app.get("/skills")
async def list_skills():
    """列出所有可用 skill。"""
    return {
        "count": len(registry),
        "skills": [s.to_prompt_dict() for s in registry.list_skills()],
    }


@app.post("/skills/{name}/execute", response_model=ExecuteResponse)
async def execute_skill(name: str, req: ExecuteRequest):
    """执行指定 skill。"""
    tc = ToolCall(action=name, parameters=req.parameters)
    result = await registry.execute(tc)
    if not result.success and "未注册" in result.error:
        raise HTTPException(status_code=404, detail=result.error)
    return ExecuteResponse(**result.to_response_dict())


@app.post("/chat", response_model=ExecuteResponse)
async def chat(req: ChatRequest):
    """用 LLM 选 skill 并执行。"""
    from openai import AsyncOpenAI
    client = AsyncOpenAI(
        api_key=os.getenv("LLM_API_KEY", "sk-placeholder"),
        base_url=os.getenv("LLM_API_URL", "https://api.openai.com/v1"),
    )

    class LLMAdapter:
        async def chat(self, messages, **kwargs):
            response = await client.chat.completions.create(
                model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
                messages=messages,
                **kwargs,
            )
            return response.choices[0].message.content

    selector = PromptSelector(LLMAdapter())
    tc = await selector.select(req.query, registry)
    if tc is None:
        raise HTTPException(status_code=400, detail="LLM 未能选择 skill")
    result = await registry.execute(tc)
    return ExecuteResponse(**result.to_response_dict())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
