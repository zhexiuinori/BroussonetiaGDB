"""Embedding 模型加载与向量化。

下载位置与镜像：
  - 缓存目录：${HF_HOME:-D:/models/hf_cache}（由 .env 配置）
  - 镜像源：${HF_ENDPOINT:-https://hf-mirror.com}（国内网络更快）
  - 关键：HF 客户端必须早于 SentenceTransformer 导入前配置好，
    否则它会读不到 .env，也不会用上我们指定的镜像
"""
import os
from pathlib import Path

# ── 在 import sentence_transformers 之前，先把环境变量从 .env 灌进来 ──
# （main.py 顶层已 load_dotenv，但这里再兜底一次，确保单独 import 也能工作）
from dotenv import load_dotenv
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

# 给 HF 一个默认值（避免 Windows 默认 C 盘膨胀）
os.environ.setdefault("HF_HOME", "D:/models/hf_cache")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from sentence_transformers import SentenceTransformer
from config import settings

_model = None


def get_embedding_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    model = get_embedding_model()
    embeddings = model.encode(texts, normalize_embeddings=True)
    return embeddings.tolist()


def embed_query(text: str) -> list[float]:
    model = get_embedding_model()
    embedding = model.encode([text], normalize_embeddings=True)
    return embedding.tolist()[0]
