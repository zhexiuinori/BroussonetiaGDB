from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import traceback
import time

from rag.pipeline import rag_query
from rag.retriever import suggest_filters
from rag.vectorstore import get_collection_count
from rag import chat_store

router = APIRouter()


SUMMARY_PROMPT = """你是构属植物基因组数据库的对话摘要助手。请将以下历史对话压缩为一段简洁的中文摘要，要求：

1. 保留用户研究的主题/基因/物种/方法
2. 保留关键事实和结论
3. 控制在 200 字以内
4. 不要加入你自己的判断
5. 直接输出摘要文本，不要加"摘要："等前缀

{history}

请输出新摘要："""


COMPRESS_PROMPT = """你是构属植物基因组数据库的对话摘要助手。

【任务】把【历史摘要】和【本次新增对话】合并压缩为一段简洁的中文摘要。

【要求】
1. 保留所有关键主题/基因/物种/工具/方法/数字/事实
2. 控制在 300-500 字
3. 用流畅段落输出
4. 直接输出摘要，不要"摘要："等前缀

__TEXT__

【输出新摘要】
"""


def _llm_summarize(text: str) -> str:
    """单阶段摘要（保留兼容）。"""
    from rag.generator import get_llm_client
    from config import settings

    client = get_llm_client()
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=[
            {"role": "system", "content": "你是一个对话摘要助手。"},
            {"role": "user", "content": SUMMARY_PROMPT.format(history=text)},
        ],
        temperature=0.2,
        max_tokens=400,
    )
    return (response.choices[0].message.content or "").strip()


def _llm_compress(text: str) -> str:
    """Compress 摘要：1 次 LLM 调用，把【历史摘要】+【本次新增对话】合并压缩。

    设计：合并重压策略，summary 始终保持 1 条。
    """
    from rag.generator import get_llm_client
    from config import settings

    client = get_llm_client()
    prompt = COMPRESS_PROMPT.replace("__TEXT__", text)
    response = client.chat.completions.create(
        model=settings.LLM_MODEL,
        messages=[
            {"role": "system", "content": "你是对话压缩助手。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=1200,
    )
    return (response.choices[0].message.content or "").strip()


class ChatRequest(BaseModel):
    message: str
    history: Optional[list[dict]] = None
    top_k: Optional[int] = None
    filters: Optional[dict] = None
    use_hybrid: Optional[bool] = True
    vector_weight: Optional[float] = 0.5
    bm25_weight: Optional[float] = 0.5
    use_rerank: Optional[bool] = False
    rerank_top_n: Optional[int] = None
    auto_filter: Optional[bool] = True
    query_rewrite: Optional[bool] = True
    session_id: Optional[str] = None
    query_feature_routing: Optional[bool] = True
    doc_type_boost_enabled: Optional[bool] = False
    min_bm25_score: Optional[float] = None
    max_history_tokens: Optional[int] = 2000
    evaluate_answer: Optional[bool] = False
    pipeline_version: Optional[int] = 1          # 1=v1(原RAG), 2=v2(6阶段)


class ChatResponse(BaseModel):
    answer: str
    sources: list[str]
    retrieved_count: int
    has_context: bool
    retrieval_mode: str
    filters_used: dict
    effective_query: Optional[str] = None
    session_id: Optional[str] = None
    prompt_type: Optional[str] = None
    quality_scores: Optional[dict] = None
    intent: Optional[str] = None                 # v2: knowledge/tool/hybrid
    confidence: Optional[float] = None           # v2: 意图置信度
    tool_results: Optional[list[dict]] = None    # v2: 工具执行结果
    plan: Optional[dict] = None                  # v2: LLM 生成的执行计划


class StatusResponse(BaseModel):
    status: str
    knowledge_count: int
    embedding_model: str
    llm_model: str
    rerank_model: str
    retrieval_mode: str


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    if not request.message or not request.message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")

    if len(request.message) > 5000:
        raise HTTPException(status_code=400, detail="消息长度不能超过5000字符")

    filters = dict(request.filters or {})
    if request.auto_filter:
        suggested = suggest_filters(request.message.strip())
        for k, v in suggested.items():
            filters.setdefault(k, v)

    # ── C3 记忆注入：从 DB 读 summary + 最近 20 条原文，覆盖前端 history ──
    db_history: Optional[list[dict]] = None
    if request.session_id:
        try:
            db_history = chat_store.build_context_messages(
                request.session_id, keep_recent=20
            )
        except Exception as e:
            # 记忆读取失败不影响主流程
            print(f"[C3] build_context_messages failed: {e}")
            db_history = None

    # 优先用 DB 读出的 history（包含 summary + 最近原文）
    # 兼容：DB 无数据时 fallback 到前端传的 history
    effective_history = db_history if db_history else request.history

    try:
        # ── Pipeline 版本路由 ──
        if request.pipeline_version == 2:
            from rag.pipeline_v2 import rag_query_v2
            result = await rag_query_v2(
                query=request.message.strip(),
                history=effective_history,
                session_id=request.session_id,
                top_k=request.top_k or 5,
            )
            result["filters_used"] = filters
            result.setdefault("sources", [])
            result.setdefault("has_context", bool(result.get("retrieved_count", 0)))
            result.setdefault("effective_query", None)
            result.setdefault("prompt_type", None)
            result.setdefault("quality_scores", None)
        else:
            result = rag_query(
                query=request.message.strip(),
                history=effective_history,
                top_k=request.top_k,
                filters=filters or None,
                use_hybrid=request.use_hybrid,
                vector_weight=request.vector_weight,
                bm25_weight=request.bm25_weight,
                use_rerank=request.use_rerank,
                rerank_top_n=request.rerank_top_n,
                query_rewrite_with_history=request.query_rewrite,
                query_feature_routing=request.query_feature_routing,
                doc_type_boost_enabled=request.doc_type_boost_enabled,
                min_bm25_score=request.min_bm25_score,
                max_history_tokens=request.max_history_tokens,
                evaluate_answer=request.evaluate_answer,
            )
            result["filters_used"] = filters

        # 记录是否使用了记忆注入
        has_summary = any(
            m.get("role") == "system" for m in (effective_history or [])
        )
        if has_summary:
            result["memory_injected"] = True

        if request.session_id is not None:
            try:
                sid = chat_store.upsert_message(
                    session_id=request.session_id,
                    role="user",
                    content=request.message.strip(),
                )
                chat_store.upsert_message(
                    session_id=sid,
                    role="assistant",
                    content=result["answer"],
                    sources=result.get("sources"),
                )
                # 30 轮 Compress 摘要：合并重压，summary 始终=1
                try:
                    triggered = chat_store.maybe_compress(
                        sid,
                        compress_fn=_llm_compress,
                    )
                    if triggered:
                        result.setdefault("warnings", []).append("已触发 30 轮 Compress 摘要")
                except Exception as e:
                    result.setdefault("warnings", []).append(f"摘要失败: {e}")
                result["session_id"] = sid
            except Exception as e:
                result["session_id"] = None
                result.setdefault("warnings", []).append(f"持久化失败: {e}")

        return ChatResponse(**result)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"RAG查询失败: {str(e)}")


@router.get("/status", response_model=StatusResponse)
async def status():
    from config import settings
    return StatusResponse(
        status="running",
        knowledge_count=get_collection_count(),
        embedding_model=settings.EMBEDDING_MODEL,
        llm_model=settings.LLM_MODEL,
        rerank_model=settings.RERANK_MODEL,
        retrieval_mode="hybrid (vector + BM25 + RRF) + optional rerank",
    )


@router.post("/sessions")
async def create_session(title: Optional[str] = None):
    sid = chat_store.create_session(title=title or "新对话")
    return {"session_id": sid, "title": title or "新对话"}


@router.get("/sessions")
async def list_sessions():
    return {"sessions": chat_store.list_sessions()}


@router.get("/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    return {"session_id": session_id, "messages": chat_store.list_messages(session_id)}


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    n = chat_store.delete_session(session_id)
    return {"deleted": n, "session_id": session_id}


# ============================================================
# Feedback 反馈闭环（D 组）
# ============================================================

class FeedbackRequest(BaseModel):
    session_id: Optional[str] = None
    message_id: Optional[int] = None      # messages 表的 id
    user_id: Optional[str] = "default"
    rating: int                            # +1 = 👍, -1 = 👎
    comment: Optional[str] = None


@router.post("/feedback")
async def post_feedback(req: FeedbackRequest):
    if req.rating not in (1, -1):
        raise HTTPException(status_code=400, detail="rating must be 1 or -1")
    fid = chat_store.add_feedback(
        session_id=req.session_id,
        message_idx=req.message_id,
        user_id=req.user_id or "default",
        rating=req.rating,
        comment=req.comment,
    )
    return {"id": fid, "rating": req.rating}


@router.get("/feedback/stats")
async def get_feedback_stats(days: int = 7, user_id: str = "default"):
    """近 N 天 👍 率统计。"""
    since_ts = time.time() - days * 86400
    with chat_store._connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS up, "
            "SUM(CASE WHEN rating=-1 THEN 1 ELSE 0 END) AS down "
            "FROM feedbacks WHERE created_at >= ? AND user_id = ?",
            (since_ts, user_id),
        ).fetchone()
    total = row["total"] or 0
    up = row["up"] or 0
    down = row["down"] or 0
    return {
        "days": days,
        "user_id": user_id,
        "total": total,
        "up": up,
        "down": down,
        "up_rate": round(up / total, 3) if total else 0.0,
    }


@router.get("/feedback/low-rated")
async def get_low_rated(limit: int = 20, user_id: str = "default"):
    """低分 query 列表：JOIN messages 取出用户原始问题。

    返回每条 👎 反馈对应的：
    - feedback_id / message_id / session_id / comment / created_at
    - query: 上一条 user 消息
    - answer: 当时的 assistant 答案（前 300 字）
    """
    with chat_store._connect() as conn:
        rows = conn.execute(
            """
            SELECT
                f.id            AS feedback_id,
                f.session_id    AS session_id,
                f.message_idx   AS message_id,
                f.comment       AS comment,
                f.created_at    AS created_at
            FROM feedbacks f
            WHERE f.rating = -1 AND f.user_id = ?
            ORDER BY f.created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()

        out: list[dict] = []
        for r in rows:
            msg_id = r["message_id"]
            # 取 assistant 答案
            ans = conn.execute(
                "SELECT content FROM messages WHERE id = ?",
                (msg_id,),
            ).fetchone()
            answer_text = (ans["content"] if ans else "") or ""
            # 取上一条 user 消息
            q = conn.execute(
                "SELECT content FROM messages "
                "WHERE session_id = ? AND role = 'user' AND created_at <= "
                "  (SELECT created_at FROM messages WHERE id = ?) "
                "ORDER BY created_at DESC LIMIT 1",
                (r["session_id"], msg_id),
            ).fetchone()
            query_text = (q["content"] if q else "") or ""
            out.append({
                "feedback_id": r["feedback_id"],
                "message_id": r["message_id"],
                "session_id": r["session_id"],
                "comment": r["comment"],
                "created_at": r["created_at"],
                "query": query_text[:200],
                "answer": answer_text[:300],
            })
    return {"count": len(out), "items": out}


@router.get("/feedback/list")
async def list_feedback(limit: int = 50, user_id: str = "default"):
    """所有反馈列表（最近的）。"""
    return {"items": chat_store.list_feedbacks(user_id=user_id, limit=limit)}
