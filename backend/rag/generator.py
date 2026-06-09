from openai import OpenAI
from config import settings
from rag.prompt_templates import route_prompt_type, get_system_prompt, PromptType
from rag.context_builder import build_messages, format_context_with_citations

_client = None


def get_llm_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_URL.replace("/chat/completions", "").replace("/v1/chat/completions", "/v1")
        )
    return _client


def generate(
    query: str,
    context: str,
    history: list[dict] = None,
    prompt_type: PromptType | str | None = None,
    max_history_tokens: int = 2000,
    temperature: float = 0.3,
    max_tokens: int = 2000,
) -> dict:
    """生成回答。

    返回 dict：
      - answer: str
      - prompt_type: str
    """
    if isinstance(prompt_type, str):
        prompt_type = PromptType(prompt_type)

    # 自动路由 prompt 类型
    if prompt_type is None:
        prompt_type = route_prompt_type(query)

    system_content = get_system_prompt(prompt_type, context)
    messages = build_messages(system_content, query, history, max_history_tokens)

    client = get_llm_client()
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )

    return {
        "answer": response.choices[0].message.content,
        "prompt_type": prompt_type.value,
    }
