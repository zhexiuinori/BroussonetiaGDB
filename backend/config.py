import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_API_URL: str = os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
    # RERANK_MODEL: 优先读 RERANK_MODEL env 变量，缺省走本地 ModelScope 缓存
    # （避免去 hf-mirror.com 触发 SSL 超时）
    RERANK_MODEL: str = os.getenv(
        "RERANK_MODEL",
        r"D:\models\modelscope_cache\BAAI\bge-reranker-base",
    )
    RERANK_ENABLED: bool = os.getenv("RERANK_ENABLED", "true").lower() == "true"
    RERANK_TOP_N: int = int(os.getenv("RERANK_TOP_N", "5"))
    RERANK_CANDIDATE_K: int = int(os.getenv("RERANK_CANDIDATE_K", "20"))

    CHROMA_PERSIST_DIR: str = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
    CHROMA_COLLECTION_NAME: str = os.getenv("CHROMA_COLLECTION_NAME", "broussonetia_knowledge")

    KNOWLEDGE_DIR: str = os.getenv("KNOWLEDGE_DIR", "./knowledge")
    TOP_K_RESULTS: int = int(os.getenv("TOP_K_RESULTS", "5"))
    CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "500"))
    CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "100"))

    RAG_BACKEND_PORT: int = int(os.getenv("RAG_BACKEND_PORT", "8000"))
    CORS_ORIGINS: list = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001").split(",")


settings = Settings()
