from rag.retriever import retrieve
from rag.context_builder import format_context_with_citations
from rag.generator import generate


def rag_query(
    query: str,
    history: list[dict] = None,
    top_k: int = None,
    filters: dict = None,
    use_hybrid: bool = True,
    vector_weight: float = 0.5,
    bm25_weight: float = 0.5,
    use_rerank: bool = False,
    rerank_top_n: int | None = None,
    query_rewrite_with_history: bool = True,
    query_feature_routing: bool = False,
    doc_type_boost_enabled: bool = False,
    min_bm25_score: float = None,
    bm25_rank_cutoff: int = None,
    max_history_tokens: int = 2000,
    evaluate_answer: bool = False,
) -> dict:
    effective_query = query
    if query_rewrite_with_history and history:
        try:
            from rag.query_rewrite import rewrite_with_history as _rwh
            effective_query = _rwh(query, history)
        except Exception:
            effective_query = query

    retrieved_docs = retrieve(
        query=effective_query,
        top_k=top_k,
        where=filters,
        use_hybrid=use_hybrid,
        vector_weight=vector_weight,
        bm25_weight=bm25_weight,
        use_rerank=use_rerank,
        rerank_top_n=rerank_top_n,
        query_feature_routing=query_feature_routing,
        doc_type_boost_enabled=doc_type_boost_enabled,
        min_bm25_score=min_bm25_score,
        bm25_rank_cutoff=bm25_rank_cutoff,
    )

    # 引用归因：[1][2][3] 编号注入
    context = format_context_with_citations(retrieved_docs)

    # 生成（自动路由 prompt 类型）
    gen_result = generate(
        query=query,
        context=context,
        history=history,
        max_history_tokens=max_history_tokens,
    )
    answer = gen_result["answer"]
    prompt_type = gen_result["prompt_type"]

    sources: list[str] = []
    for doc in retrieved_docs:
        source = doc["metadata"].get("source", "未知来源")
        if source not in sources:
            sources.append(source)

    mode_parts: list[str] = []
    mode_parts.append("hybrid" if use_hybrid else "vector")
    if use_rerank:
        mode_parts.append("rerank")
    if effective_query != query:
        mode_parts.append("rewritten")
    mode_parts.append(prompt_type)

    result = {
        "answer": answer,
        "sources": sources,
        "retrieved_count": len(retrieved_docs),
        "has_context": bool(context),
        "retrieval_mode": "+".join(mode_parts),
        "effective_query": effective_query if effective_query != query else None,
        "prompt_type": prompt_type,
    }

    # 可选：答案质量评估
    if evaluate_answer:
        try:
            from rag.answer_evaluator import evaluate_answer as _eval
            scores = _eval(query=query, context=context, answer=answer)
            result["quality_scores"] = scores
        except Exception as e:
            result["quality_scores"] = {"error": str(e)}

    return result
