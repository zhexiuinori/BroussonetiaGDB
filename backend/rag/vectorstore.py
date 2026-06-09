import chromadb
from config import settings
from rag.embedding import embed_texts, embed_query

_client = None
_collection = None


def get_chroma_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
    return _client


def get_collection() -> chromadb.Collection:
    global _collection
    if _collection is None:
        client = get_chroma_client()
        _collection = client.get_or_create_collection(
            name=settings.CHROMA_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )
    return _collection


def add_documents(documents: list[str], metadatas: list[dict], ids: list[str]):
    collection = get_collection()
    embeddings = embed_texts(documents)
    collection.add(
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
        ids=ids
    )


def upsert_documents(documents: list[str], metadatas: list[dict], ids: list[str]):
    collection = get_collection()
    embeddings = embed_texts(documents)
    collection.upsert(
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
        ids=ids
    )


def delete_by_ids(ids: list[str]):
    if not ids:
        return
    collection = get_collection()
    collection.delete(ids=ids)


def delete_by_metadata(where: dict):
    if not where:
        return 0
    collection = get_collection()
    collection.delete(where=where)
    return collection.count()


def fetch_by_metadata(where: dict, limit: int | None = None) -> list[dict]:
    if not where:
        return []
    collection = get_collection()
    kwargs = {"where": where, "include": ["metadatas"]}
    if limit is not None:
        kwargs["limit"] = limit
    res = collection.get(**kwargs)
    out: list[dict] = []
    for i, _id in enumerate(res.get("ids", [])):
        out.append({"id": _id, "metadata": res["metadatas"][i] if res.get("metadatas") else {}})
    return out


def list_distinct_metadata(field: str, where: dict | None = None) -> list:
    collection = get_collection()
    kwargs = {"include": ["metadatas"]}
    if where:
        kwargs["where"] = where
    res = collection.get(**kwargs)
    seen: set = set()
    for md in res.get("metadatas", []) or []:
        if md and field in md:
            seen.add(md[field])
    return sorted(seen)


def search(query: str, top_k: int = None) -> list[dict]:
    collection = get_collection()
    k = top_k or settings.TOP_K_RESULTS

    if collection.count() == 0:
        return []

    query_embedding = embed_query(query)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(k, collection.count()),
        include=["documents", "metadatas", "distances"]
    )

    retrieved = []
    if results and results["documents"]:
        for i, doc in enumerate(results["documents"][0]):
            retrieved.append({
                "content": doc,
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else 0.0
            })
    return retrieved


def search_with_filter(query: str, top_k: int = None, where: dict | None = None) -> list[dict]:
    collection = get_collection()
    k = top_k or settings.TOP_K_RESULTS
    if collection.count() == 0:
        return []

    query_embedding = embed_query(query)
    kwargs = {
        "query_embeddings": [query_embedding],
        "n_results": min(k, collection.count()),
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where
    results = collection.query(**kwargs)

    retrieved = []
    if results and results.get("documents"):
        ids = results.get("ids", [[]])[0]
        for i, doc in enumerate(results["documents"][0]):
            retrieved.append({
                "id": ids[i] if i < len(ids) else None,
                "content": doc,
                "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                "distance": results["distances"][0][i] if results.get("distances") else 0.0,
            })
    return retrieved


def get_collection_count() -> int:
    collection = get_collection()
    return collection.count()


def reset_collection():
    global _collection
    client = get_chroma_client()
    try:
        client.delete_collection(settings.CHROMA_COLLECTION_NAME)
    except Exception:
        pass
    _collection = client.get_or_create_collection(
        name=settings.CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )
