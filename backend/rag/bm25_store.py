from __future__ import annotations

import os
import pickle
import re
import tempfile
from pathlib import Path

os.environ.setdefault("TMPDIR", str(Path.home() / ".cache"))
tempfile.tempdir = str(Path.home() / ".cache")
try:
    Path(tempfile.gettempdir()).mkdir(parents=True, exist_ok=True)
except Exception:
    pass

import jieba
from rank_bm25 import BM25Okapi

from config import settings
from rag.vectorstore import get_collection, get_chroma_client

_INDEX_FILE = Path(settings.CHROMA_PERSIST_DIR) / "bm25_index.pkl"
_BM25_VERSION = 1

_bm25: BM25Okapi | None = None
_ids: list[str] = []
_chunk_dict: dict[str, dict] = {}
_cached_count: int = 0

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")


def _tokenize(text: str) -> list[str]:
    if not text:
        return []
    out: list[str] = []
    for tok in jieba.cut(text):
        tok = tok.strip()
        if not tok:
            continue
        if _TOKEN_RE.search(tok):
            out.append(tok)
    return out


def _meta_match(where: dict, meta: dict) -> bool:
    for k, v in where.items():
        mv = meta.get(k)
        if isinstance(v, list):
            if mv not in v:
                return False
        elif isinstance(v, dict):
            op = v.get("$in")
            if op is not None and mv not in op:
                return False
            op = v.get("$ne")
            if op is not None and mv == op:
                return False
        else:
            if mv != v:
                return False
    return True


def _is_fresh(cache: dict) -> bool:
    if cache.get("version") != _BM25_VERSION:
        return False
    if cache.get("count") != get_collection_count_safe():
        return False
    return True


def get_collection_count_safe() -> int:
    try:
        return get_collection().count()
    except Exception:
        return 0


def _build() -> dict:
    count = get_collection_count_safe()
    if _INDEX_FILE.exists():
        try:
            with open(_INDEX_FILE, "rb") as f:
                cache = pickle.load(f)
            if _is_fresh(cache):
                return cache
        except Exception:
            pass

    collection = get_collection()
    client = get_chroma_client()

    ids: list[str] = []
    corpus: list[list[str]] = []
    chunk_dict: dict[str, dict] = {}

    if count > 0:
        offset = 0
        page = 500
        while True:
            res = collection.get(limit=page, offset=offset, include=["documents", "metadatas"])
            got_ids = res.get("ids", [])
            if not got_ids:
                break
            for j, cid in enumerate(got_ids):
                content = (res.get("documents") or [""])[j] or ""
                md = (res.get("metadatas") or [{}])[j] or {}
                ids.append(cid)
                corpus.append(_tokenize(content))
                chunk_dict[cid] = {"content": content, "metadata": md}
            offset += len(got_ids)
            if len(got_ids) < page:
                break

    bm25 = BM25Okapi(corpus) if corpus else None
    cache = {
        "version": _BM25_VERSION,
        "count": count,
        "ids": ids,
        "chunk_dict": chunk_dict,
        "bm25": bm25,
    }

    _INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(_INDEX_FILE, "wb") as f:
            pickle.dump(cache, f)
    except Exception:
        pass
    return cache


def _ensure_loaded() -> None:
    global _bm25, _ids, _chunk_dict, _cached_count
    if _bm25 is not None and _cached_count == get_collection_count_safe():
        return
    cache = _build()
    _bm25 = cache["bm25"]
    _ids = cache["ids"]
    _chunk_dict = cache["chunk_dict"]
    _cached_count = cache["count"]


def invalidate() -> None:
    global _bm25, _ids, _chunk_dict, _cached_count
    _bm25 = None
    _ids = []
    _chunk_dict = {}
    _cached_count = 0
    if _INDEX_FILE.exists():
        try:
            _INDEX_FILE.unlink()
        except Exception:
            pass


def search(query: str, top_k: int = 20, where: dict | None = None) -> list[tuple[str, float]]:
    _ensure_loaded()
    if _bm25 is None or not _ids:
        return []
    tokens = _tokenize(query)
    if not tokens:
        return []
    scores = _bm25.get_scores(tokens)

    pairs: list[tuple[str, float]] = []
    for i, cid in enumerate(_ids):
        s = float(scores[i])
        if s <= 0:
            continue
        if where:
            meta = _chunk_dict[cid]["metadata"]
            if not _meta_match(where, meta):
                continue
        pairs.append((cid, s))
    pairs.sort(key=lambda x: x[1], reverse=True)
    return pairs[:top_k]


def get_chunk(cid: str) -> dict | None:
    _ensure_loaded()
    return _chunk_dict.get(cid)
