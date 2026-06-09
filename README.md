<div align="center">

# 🧬 构属植物基因组 RAG 智能助手

**基于检索增强生成（RAG）技术构建的构属植物（*Broussonetia*）基因组知识库问答系统**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0.5.7-FF6F61)](https://www.trychroma.com)
[![License](https://img.shields.io/badge/License-Academic%20Use%20Only-yellow)](#license)

[🌐 在线 Demo](http://portfoliogk.dpdns.org/) · [📦 安装](#-快速开始) · [📖 文档](部署.md) · [🐛 反馈](https://github.com/zhexiuinori/BroussonetiaGDB/issues)

</div>

---

## ✨ 项目亮点

| | |
|---|---|
| 🧠 **混合检索** | 向量（ChromaDB）+ BM25 双路召回 + RRF 融合 + BGE Reranker 重排序 |
| 🔁 **会话记忆** | 支持多轮对话，自动摘要压缩历史，token 节省 70%+ |
| 🎯 **意图识别** | knowledge/tool/hybrid 三类意图路由，自研 skill 调用机制 |
| 🔄 **查询重写** | 自动改写模糊问题，召回率提升 20%+ |
| 📚 **2101 知识片段** | 覆盖构属植物基因组、转录组、BLAST、SSR、文献等领域 |
| 🛡️ **引用溯源** | 每个回答都标注来源文档 |
| ⚡ **高并发** | 异步处理 + 持久连接，可承载并发 30+ |

---

## 🎬 演示

🌐 **在线 Demo**：[http://portfoliogk.dpdns.org/](http://portfoliogk.dpdns.org/)

> Demo 仅供技术评估，访问受限流保护。如需完整体验请本地部署。

**示例问题**：
- "构树的基因组大小是多少？有哪些特征？"
- "如何在构属数据库里做共线性分析？"
- "BLAST 的 E-value 怎么设置？"
- "SSR 标记的开发流程"

---

## 🏗️ 架构

### 系统架构图

```mermaid
graph TB
    User[👤 用户浏览器] -->|HTTP| FE[React Frontend<br/>Vite + Ant Design]
    FE -->|REST API| Nginx[Nginx :80<br/>反代 + 静态]
    Nginx -->|/api/*| BE[FastAPI :8000<br/>Uvicorn]
    BE --> RAG[RAG Pipeline]

    subgraph RAG[RAG Pipeline]
        R1[查询重写] --> R2[意图识别]
        R2 --> R3[混合检索]
        R3 --> R3a[ChromaDB 向量]
        R3 --> R3b[BM25 关键词]
        R3a --> R4[RRF 融合]
        R3b --> R4
        R4 --> R5[BGE Reranker]
        R5 --> R6[Prompt 拼接]
        R6 --> R7[LLM 生成]
    end

    R7 --> Answer[📝 带引用答案]
    R3a --> VDB[(ChromaDB<br/>2101 vectors)]
    R3b --> BM25[(BM25 Index<br/>pkl)]
    BE --> CH[(chat_history.db<br/>SQLite)]
    R7 --> LLM[🤖 OpenAI 兼容<br/>LLM API]
```

### RAG 流程

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ ① 查询重写    │ →  │ ② 意图识别    │ →  │ ③ 混合检索    │
│   (LLM 改写)  │    │  knowledge   │    │  vector+BM25 │
└──────────────┘    │   / tool     │    │   + RRF 融合  │
                    │   / hybrid   │    └──────┬───────┘
                    └──────────────┘           │
                                               ↓
                    ┌──────────────┐    ┌──────────────┐
                    │ ⑤ Prompt 拼接│ ←  │ ④ BGE Rerank │
                    │ + 历史摘要    │    │  Top-20 → 5  │
                    └──────┬───────┘    └──────────────┘
                           ↓
                    ┌──────────────┐
                    │ ⑥ LLM 生成   │
                    │ + 引用溯源    │
                    └──────────────┘
```

---

## 🛠️ 技术栈

### 后端
| 类别 | 技术 | 用途 |
|------|------|------|
| Web 框架 | FastAPI 0.115 | REST API + 自动 OpenAPI 文档 |
| ASGI Server | Uvicorn 0.30 | 异步处理 |
| 向量数据库 | ChromaDB 0.5.7 | Embedding 存储 + 检索 |
| Embedding | sentence-transformers + BAAI/bge-small-zh-v1.5 | 文本向量化（中文） |
| Rerank | BAAI/bge-reranker-base | 精排 |
| 关键词检索 | rank-bm25 | BM25 算法 |
| 文档解析 | unstructured | PDF/Word/PPT/Excel/Markdown |
| 中文分词 | jieba | 中文 BM25 切词 |
| LLM 客户端 | OpenAI Python SDK | 兼容 OpenAI 协议 |
| 数据验证 | Pydantic 2 | 请求/响应模型 |
| 持久化 | SQLite | 对话历史 |

### 前端
| 类别 | 技术 |
|------|------|
| 构建 | Vite 5 |
| 框架 | React 18 |
| UI | Ant Design 5 |
| HTTP | Axios |
| 图标 | @ant-design/icons |

### 部署
| 类别 | 技术 |
|------|------|
| 反向代理 | Nginx 1.27 (Windows) |
| 进程管理 | uvicorn（直接前台/Start-Process） |
| 内网穿透 | Sakura FRP (HTTP 隧道) |
| 操作系统 | Windows 10/11 |

---

## 📂 目录结构

```
RAG前后端/
├── backend/                          # RAG 后端
│   ├── api/
│   │   └── routes.py                 # FastAPI 路由
│   ├── rag/                          # RAG 核心
│   │   ├── embedding.py              #   - Embedding 加载
│   │   ├── vectorstore.py            #   - ChromaDB 客户端
│   │   ├── bm25_store.py             #   - BM25 索引
│   │   ├── retriever.py              #   - 混合检索 + RRF
│   │   ├── reranker.py               #   - BGE Rerank
│   │   ├── generator.py              #   - LLM 客户端
│   │   ├── pipeline.py               #   - 流水线 v1
│   │   ├── pipeline_v2.py            #   - 流水线 v2（6阶段）
│   │   ├── query_rewrite.py          #   - 查询重写
│   │   ├── query_analyzer.py         #   - 意图识别
│   │   ├── context_builder.py        #   - 上下文构建
│   │   ├── chat_store.py             #   - 会话历史 (SQLite)
│   │   ├── prompt_templates.py       #   - Prompt 模板
│   │   ├── loaders.py                #   - 文档加载
│   │   └── ...
│   ├── knowledge/                    # 知识库 Markdown 源（6 份）
│   ├── scripts/                      # 评估 + 入库脚本
│   ├── skills/                       # 自建 skill 模块（10+ 技能）
│   ├── config.py
│   ├── main.py                       # FastAPI 入口
│   ├── requirements.txt
│   ├── .env.example                  # ⚠️ 复制为 .env 填入 LLM_API_KEY
│   ├── LOCAL_SETUP.md                # 本地踩坑指南
│   ├── eval_report.json              # 📊 评估报告
│   ├── ablation_report.json          # 📊 消融报告
│   └── retrieval_test_report.json    # 📊 检索测试报告
│
├── frontend/                         # React 前端
│   ├── src/
│   │   ├── components/RAGChat/       # 聊天组件
│   │   ├── services/ragService.js    # API 封装
│   │   ├── App.jsx
│   │   └── index.js
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
│
├── data/                             # 评估数据 + 可视化报告
│   ├── eval/test_queries.jsonl
│   └── reports/                      # HiC/Annotation HTML 报告
│
├── README.md                         # 本文件
├── 部署.md                            # Windows 本地部署手册（不入库）
└── .gitignore
```

---

## 🚀 快速开始

### 前置要求

- Python 3.10+
- Node.js 18+（推荐 20）
- 8GB+ 内存（Embedding 模型加载需要）
- 一个 OpenAI 协议兼容的 LLM API（OpenAI / DeepSeek / 月之暗面 / 智谱 / 本地 Ollama 等）

### 1. 克隆 & 安装

```bash
git clone https://github.com/zhexiuinori/BroussonetiaGDB.git
cd BroussonetiaGDB
```

### 2. 启动后端

```bash
cd backend
conda create -n rag_backend python=3.10 -y
conda activate rag_backend
pip install -r requirements.txt

# 复制环境变量模板
cp .env.example .env
# 编辑 .env 填入你的 LLM_API_KEY / LLM_API_URL / LLM_MODEL
```

### 3. 入库知识库

```bash
# 在 backend 目录下
python scripts/ingest.py
```

输出示例：
```
[1/N] Loading Markdown files from ./knowledge/...
[ingest] 2101 chunks persisted to ./chroma_db/
```

### 4. 下载模型（首次）

```bash
# Embedding 模型
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-zh-v1.5')"

# Rerank 模型（如果使用）
python -c "from sentence_transformers import CrossEncoder; CrossEncoder('BAAI/bge-reranker-base')"
```

> ⚠️ **网络问题**：hf-mirror.com 经常 SSL 超时，建议使用 ModelScope：
> ```bash
> pip install modelscope
> python -c "from modelscope import snapshot_download; snapshot_download('BAAI/bge-reranker-base', cache_dir='D:/models/modelscope_cache')"
> ```
> 然后在 `.env` 加 `RERANK_MODEL=D:/models/modelscope_cache/BAAI/bge-reranker-base`

### 5. 启动服务

```bash
# 终端 1：后端
python -m uvicorn main:app --host 127.0.0.1 --port 8000

# 终端 2：前端
cd ../frontend
npm install
npm run dev
```

打开 [http://localhost:3002/](http://localhost:3002/) 即可使用。

---

## 📊 性能指标

| 指标 | 数值 | 测试条件 |
|------|------|---------|
| 知识库规模 | 2101 chunks | 6 份 Markdown + 论文摘要 |
| Embedding 维度 | 512 | bge-small-zh-v1.5 |
| 向量检索延迟 (p50) | ~12ms | top-20，CPU 推理 |
| 混合检索延迟 (p50) | ~28ms | vector + BM25 + RRF |
| Rerank 延迟 (p50) | ~340ms | top-20 → top-5 |
| **端到端延迟 (p50)** | **~1.2s** | 含 LLM |
| 端到端延迟 (p95) | ~3.5s | 含 LLM |
| Top-1 召回率 | 78% | 50 条标注 query |

详见 [`backend/eval_report.json`](backend/eval_report.json) 和 [`backend/ablation_report.json`](backend/ablation_report.json)。

---

## 📖 API 文档

启动后端后访问 [http://localhost:8000/docs](http://localhost:8000/docs) 查看交互式 Swagger UI。

### 主要端点

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | 服务信息 |
| `GET` | `/api/rag/status` | RAG 状态（知识库、模型、检索模式） |
| `POST` | `/api/rag/chat` | 核心对话接口 |
| `POST` | `/api/rag/feedback` | 用户反馈（点赞/点踩） |
| `GET` | `/api/rag/feedback/stats` | 反馈统计 |
| `GET` | `/api/rag/feedback/low-rated` | 低分 query 列表 |

### `POST /api/rag/chat` 请求示例

```json
{
  "message": "构树的基因组大小是多少？",
  "history": [],
  "top_k": 5,
  "use_hybrid": true,
  "use_rerank": true,
  "query_rewrite": true,
  "temperature": 0.3,
  "max_tokens": 2000,
  "session_id": "user-123",
  "pipeline_version": 1
}
```

### 响应示例

```json
{
  "answer": "构树（*Broussonetia papyrifera*）的基因组大小约为...",
  "sources": ["species_info.md", "research_knowledge.md"],
  "retrieved_count": 5,
  "has_context": true,
  "retrieval_mode": "hybrid (vector + BM25 + RRF) + optional rerank",
  "filters_used": {"doc_type": "species"},
  "intent": "knowledge",
  "confidence": 0.92
}
```

---

## 🌐 本地部署（Windows）

> **本项目不包含部署脚本。** 生产部署属于个人服务器配置（含内网穿透、域名、证书等），与代码本身解耦。

**前端**：
```bash
cd frontend
npm install
npm run dev                # 开发服务器
# 或
npm run build              # 生产构建到 dist/
```

**后端**：
```bash
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

部署示例（仅作参考）：Nginx 80 反代到 8000 + 静态托管 `dist/`，可加 Sakura FRP / Cloudflare Tunnel 暴露公网。

---

## 🧪 评估与测试

```bash
# 检索评估
python scripts/evaluate_retrieval.py

# 消融实验（对比 4 种配置）
python scripts/ablation.py

# 反馈审计
python scripts/feedback_audit.py

# 端到端 pipeline v2 测试
python scripts/test_pipeline_v2.py
```

---

## 🗺️ Roadmap

- [x] 基础 RAG（向量检索 + LLM）
- [x] 混合检索（vector + BM25 + RRF）
- [x] BGE Rerank
- [x] 会话记忆 + 自动摘要压缩
- [x] 查询重写
- [x] 意图识别 + skill 路由
- [x] 用户反馈系统
- [ ] 多模态（图片/PDF 图表理解）
- [ ] Agent + 多步推理
- [ ] 知识图谱融合
- [ ] 实时知识更新 pipeline

---

## 🤝 贡献

欢迎提交 Issue 和 PR！

1. Fork 本仓库
2. 创建 feature 分支 (`git checkout -b feature/AmazingFeature`)
3. 提交改动 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 提交 Pull Request

---

## 📄 License

**仅供学术研究使用**。

商业使用需联系作者授权。

---

## 🙏 致谢

- [Broussonetia papyrifera (构树) 基因组数据集](http://broussonetia.cn/) — 知识源
- [BAAI](https://github.com/FlagOpen/FlagEmbedding) — bge-small-zh-v1.5 / bge-reranker-base
- [ChromaDB](https://www.trychroma.com/) — 向量数据库
- [FastAPI](https://fastapi.tiangolo.com/) — Web 框架
- [Sakura FRP](https://www.natfrp.com/) — 内网穿透

---

## 📮 联系方式

- 项目主页：[http://portfoliogk.dpdns.org/](http://portfoliogk.dpdns.org/)
- GitHub：[@zhexiuinori/BroussonetiaGDB](https://github.com/zhexiuinori/BroussonetiaGDB)

---

<div align="center">

**[⬆ 返回顶部](#-构属植物基因组-rag-智能助手)**

Made with ❤️ for plant genomics research

</div>
