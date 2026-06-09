# 本地启动与依赖安装踩坑指南

> 本文件记录 RAG 前后端在本地环境实际跑通所踩过的所有坑，**不上传 GitHub**。遇到问题时按本文对照排查。

---

## 环境信息

- 主机：Hanying 用户，Linux
- 系统 Python：`/home/packages/miniconda3/envs/Hanying_HY/bin/python` (Python 3.8.13)
- 系统 Node：`/usr/bin/node` (Node 10.19.0)
- `~/.bashrc` 中有污染环境的设置（见后文），不要随便改

---

## 1. Python 环境踩坑

### 1.1 必须创建独立的 Conda 环境

**不能直接用 `Hanying_HY`（Python 3.8）**，原因有二：

1. 后端代码用了 Python 3.9+ 的类型注解 `list[str]`、`list[list[float]]`，3.8 不支持
2. `~/.bashrc` 中有这一行污染：
   ```bash
   export PYTHONPATH=/home/packages/miniconda3/envs/Hanying_HY/lib/python3.8/site-packages:$PYTHONPATH
   ```
   任何 Python 进程的 `sys.path` 都会被注入 Hanying_HY 的 site-packages，pip 装包时也会把包装到 Hanying_HY 目录而不是新环境。

### 1.2 创建环境（推荐 Python 3.10）

```bash
conda create -n rag_backend python=3.10 -y
```

### 1.2.1 实际生产用 `mineru_env`（不是 `rag_backend`）

> **重要更新**：`rag_backend` 环境里 `openai==1.51.0` + `httpx==0.28.1` **不兼容**（`proxies` 参数已被 httpx 0.28 移除），调 LLM 全路都会报 `Client.__init__() got an unexpected keyword argument 'proxies'`。
>
> 实测 `mineru_env` 环境是 `openai==2.40.0` + `httpx==0.28.1`（openai 2.x 已修），当前生产后端进程实际跑在 `mineru_env`：
>
> ```bash
> ps -ef | grep uvicorn
> # Hanying 2156011 ... /home/packages/miniconda3/envs/mineru_env/bin/python -m uvicorn ...
> ```
>
> **新装包必须用 mineru_env**，不要用 rag_backend。如果要重建环境：
>
> ```bash
> # 不要 conda create，直接复用 mineru_env
> env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/pip install -r requirements.txt
> ```
>
> 验证环境是否健康：
>
> ```bash
> env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/python -c \
>   "import openai, httpx; print('openai', openai.__version__, 'httpx', httpx.__version__)"
> # 期望：openai >= 2.0  httpx == 0.28.x
> ```

### 1.3 启动服务时必须 `unset PYTHONPATH`

```bash
env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

> `conda activate mineru_env` 在这台机器上**不生效**（`~/.bashrc` 末尾有 `conda deactivate` 撤销），所以必须用绝对路径调用 python/pip。

### 1.4 pip install 镜像源配置

PyPI 官方源和阿里云都不可达，只有清华源通：

```bash
env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/pip config set global.trusted-host pypi.tuna.tsinghua.edu.cn
```

### 1.5 sentence-transformers 降版本

`requirements.txt` 默认写 `3.3.1`，清华源上没这个版本（要求 Python 3.9+ 的 puccinialin）。**降级到 `3.2.1`**：

```diff
- sentence-transformers==3.3.1
+ sentence-transformers==3.2.1
```

### 1.6 tokenizers 必须锁定到 0.20.3

`sentence-transformers 3.2.1` 依赖 `tokenizers<0.21`，但 `0.21.0` 在清华源上没有 Python 3.10 wheels（需要 Rust 扩展 `puccinialin` 编译）。**显式锁定 0.20.3**：

```diff
  sentence-transformers==3.2.1
+ tokenizers==0.20.3
```

### 1.7 第一次错误安装的污染（已知风险）

在排查上面的 `PYTHONPATH` 问题前，曾误装 54 个 RAG 相关包到 `Hanying_HY/lib/python3.8/site-packages/`：

> 已知风险：fastapi 0.115.0, chromadb 0.5.7, sentence-transformers 3.2.1, openai 1.51.0, pydantic 2.9.2, tokenizers 0.20.3, torch 2.4.1, transformers 4.46.3, huggingface-hub 0.36.2, onnxruntime 1.19.2, 12 个 nvidia-cuda-*, 9 个 opentelemetry-*, chroma-hnswlib, orjson, networkx, safetensors, regex, requests-oauthlib, posthog, bcrypt, backoff, asgiref, anyio, watchfiles, typer, rich, etc.

**当前决定**：不卸载，让它们留在 Hanying_HY 里（不冲突，但占空间）。如要卸载，用：

```bash
/home/packages/miniconda3/envs/Hanying_HY/bin/pip uninstall -y \
  fastapi fastapi-cli uvicorn python-dotenv pydantic pydantic_core \
  chromadb chroma-hnswlib chromadb-client sentence-transformers tokenizers \
  transformers huggingface-hub torch torchvision torchaudio triton \
  safetensors onnxruntime openai httpx httpcore h11 httptools anyio \
  starlette asgiref watchfiles rich typer shellingham click \
  opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp-proto-grpc \
  opentelemetry-exporter-otlp-proto-common opentelemetry-proto \
  opentelemetry-semantic-conventions opentelemetry-instrumentation \
  opentelemetry-instrumentation-asgi opentelemetry-instrumentation-fastapi \
  opentelemetry-util-http opentelemetry-instrumentation-wsgi \
  nvidia-cublas-cu12 nvidia-cuda-cupti-cu12 nvidia-cuda-nvrtc-cu12 \
  nvidia-cuda-runtime-cu12 nvidia-cudnn-cu12 nvidia-cufft-cu12 \
  nvidia-curand-cu12 nvidia-cusolver-cu12 nvidia-cusparse-cu12 \
  nvidia-nccl-cu12 nvidia-nvjitlink-cu12 nvidia-nvtx-cu12 \
  jinja2 jiter oauthlib requests-oauthlib pygments pypika pyyaml \
  mdurl markdown-it-py mmh3 orjson networkx overrides protobuf \
  posthog regex tenacity tomli tqdm typing-extensions uvloop \
  websockets websocket-client wrapt durationpy coloredlogs \
  distro exceptiongroup filelock flatbuffers graphlib humanfriendly \
  kubernetes annotated-types bcrypt backoff googleapis-common-protos \
  grpcio sympy mpmath nvidia-cuda-nvtx-cu12 nvidia-cufft-cu12 nvidia-cuda-runtime-cu12
```

---

## 2. Node.js 升级踩坑

### 2.1 系统 Node 10 太老

`Node 10.19.0` 不支持现代构建工具：
- `react-scripts 5.0.1` 要求 Node 14+
- `Vite 5.x` 要求 Node 18+

`npm install` 能成功，但运行 `vite` 会报 `SyntaxError: Unexpected token {`。

### 2.2 升级方案：下载预编译二进制

不能用 `nvm`（无 sudo 权限，无 nvm 工具）。从 npmmirror 下载 Node 18 预编译：

```bash
cd /home/Hanying
curl -L -o node-v18.20.0-linux-x64.tar.xz \
  "https://registry.npmmirror.com/-/binary/node/v18.20.0/node-v18.20.0-linux-x64.tar.xz"
tar -xJf node-v18.20.0-linux-x64.tar.xz
```

下载后路径：`/home/Hanying/node-v18.20.0-linux-x64/`

### 2.3 npm 脚本的 shebang 陷阱

直接调用 `/home/Hanying/node-v18.20.0-linux-x64/bin/npm` 会报：
```
ERROR: npm v10.5.0 is known not to run on Node.js v10.19.0
```

原因：`bin/npm` 脚本的 shebang 是 `#!/usr/bin/env node`，`/usr/bin/env` 找的是 PATH 中第一个 node，由于 `/usr/bin` 在前面，找到的是系统 Node 10。

**解决**：在 PATH 前面加 Node 18：

```bash
export PATH=/home/Hanying/node-v18.20.0-linux-x64/bin:$PATH
```

之后 `which node` 和 `which npm` 都应指向新版本。

### 2.4 持久化（可选）

如果想每次终端自动用 Node 18，可在 `~/.bashrc` 末尾加（**会污染原用户的 PATH，但只影响你的 shell 启动**）：

```bash
export PATH=/home/Hanying/node-v18.20.0-linux-x64/bin:$PATH
```

或者在 `frontend/` 目录下创建一个 `start.sh`：

```bash
#!/bin/bash
export PATH=/home/Hanying/node-v18.20.0-linux-x64/bin:$PATH
npm run dev
```

---

## 3. Vite 改造踩坑

### 3.1 为什么不用 react-scripts

`react-scripts 5.0.1` 要求 Node 14+，与系统 Node 10 不兼容。

### 3.2 Vite 5 + Vite Plugin React 4

改用 Vite 5（最快、最现代），但需配套 Node 18+。

**package.json** 关键依赖：

```json
{
  "devDependencies": {
    "@vitejs/plugin-react": "^4.2.1",
    "vite": "^5.0.0"
  }
}
```

### 3.3 Vite 配置要点

新建 `frontend/vite.config.js`：

```js
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  esbuild: {
    loader: 'jsx',
    include: /src\/.*\.[jt]sx?$/,
    exclude: [],
  },
  optimizeDeps: {
    include: ['react', 'react-dom', 'react-dom/client', 'antd', '@ant-design/icons'],
    esbuildOptions: {
      loader: {
        '.js': 'jsx',
        '.jsx': 'jsx',
      },
    },
  },
  server: {
    host: '0.0.0.0',
    port: 3002,                              // 避开原 genome-browser 3000
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',     // 代理到 RAG 后端
        changeOrigin: true,
      },
    },
  },
});
```

### 3.4 Vite 约定 index.html 在根目录

`public/index.html` 移为根目录的 `index.html`（Vite 不识别 `public/index.html`），并修改 script 标签：

```html
<script type="module" src="/src/index.js"></script>
```

### 3.5 源代码 bug：`useState(false];`

**最重要的坑**。`src/components/RAGChat/index.jsx` 第 30 行原本写错：
```js
const [isLoading, setIsLoading] = useState(false];  // ❌ 误用 ] 闭合
```
应为：
```js
const [isLoading, setIsLoading] = useState(false);  // ✅ 用 ) 闭合
```

症状：Vite 报 `Internal server error: Unexpected token, expected ","` 在 `RAGChat/index.jsx:30:50`。

**修复命令**（一行 sed）：

```bash
sed -i '30s/false\];/false);/' /home/Hanying/Genebrowse/testGenebrowse/RAG前后端/frontend/src/components/RAGChat/index.jsx
```

或用编辑器手动改。

---

## 4. 启动服务与排错

### 4.1 完整启动顺序

```bash
# === 后端（用 mineru_env，不用 rag_backend，见 1.2.1）===
cd /home/Hanying/Genebrowse/testGenebrowse/RAG前后端/backend
env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000

# === 前端（新开终端）===
export PATH=/home/Hanying/node-v18.20.0-linux-x64/bin:$PATH
cd /home/Hanying/Genebrowse/testGenebrowse/RAG前后端/frontend
npm run dev
```

### 4.2 健康检查

```bash
# 后端
curl http://127.0.0.1:8000/
curl http://127.0.0.1:8000/api/rag/status

# 前端（应返回 HTML）
curl -I http://127.0.0.1:3002/

# API 代理测试（前端 → 后端）
curl http://127.0.0.1:3002/api/rag/status
```

### 4.3 常见错误

| 症状 | 原因 | 解决 |
|------|------|------|
| 后端起不来：`TypeError: 'type' object is not subscriptable` | 用了 Hanying_HY 的 Python 3.8 | 用 mineru_env 的 Python 3.10 + 绝对路径 |
| 后端能起但 `ModuleNotFoundError: pydantic_core` | PYTHONPATH 污染 | `env -u PYTHONPATH` 启动 |
| pip install 把包装到 Hanying_HY | PYTHONPATH 污染 | `env -u PYTHONPATH` 装包 |
| 调 LLM 报 `Client.__init__() got an unexpected keyword argument 'proxies'` | rag_backend 环境 openai 1.51 + httpx 0.28 不兼容 | 改用 `mineru_env`（openai 2.40），见 1.2.1 |
| 前端 `SyntaxError: Unexpected token {` | 系统 Node 10 跑 Vite 5 | 用 Node 18 + PATH 调整 |
| 前端 `Internal server error: Unexpected token (30:50)` | RAGChat/index.jsx bug | 修 30 行 `false];` → `false);` |
| 前端 JSX 解析错误 | esbuild 没识别 .jsx | vite.config.js 加 `optimizeDeps.esbuildOptions.loader: { '.jsx': 'jsx' }` |
| 前端 `npm` 报 Node 10 不兼容 | PATH 没调整 | `export PATH=/home/Hanying/node-v18.20.0-linux-x64/bin:$PATH` |

### 4.4 进程检查

```bash
# 查看后端
ps aux | grep uvicorn

# 查看 Vite
ps aux | grep vite

# 查看端口
ss -tlnp | grep -E "3002|8000"
```

### 4.5 停止服务

```bash
# 停后端
pkill -f "uvicorn main:app"

# 停前端
pkill -f "vite"
```

---

## 5. 知识库入库（可选）

```bash
cd /home/Hanying/Genebrowse/testGenebrowse/RAG前后端/backend
env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/python scripts/ingest.py
```

首次运行会下载 `BAAI/bge-small-zh-v1.5` 模型（约 95MB）到 `~/.cache/huggingface/hub/`。

入库完成后 `/api/rag/status` 的 `knowledge_count` 应大于 0。

---

## 6. 配置 .env

复制示例配置：

```bash
cd /home/Hanying/Genebrowse/testGenebrowse/RAG前后端/backend
cp .env.example .env
```

`.env` 关键字段：
- `LLM_API_KEY`：LLM 服务的 API key（**敏感信息，不要 commit**）
- `LLM_API_URL`：兼容 OpenAI 协议的 chat completions URL
- `LLM_MODEL`：模型名

可复用原 `genome-browser-backend/.env` 中的 NVIDIA key。
