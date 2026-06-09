from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from config import settings
from api.routes import router

app = FastAPI(
    title="构属植物基因组数据库 RAG 服务",
    description="基于检索增强生成的AI智能助手后端",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/rag", tags=["RAG"])


@app.get("/")
async def root():
    return {
        "service": "Broussonetia Genome RAG Service",
        "version": "1.0.0",
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=settings.RAG_BACKEND_PORT,
        reload=True
    )
