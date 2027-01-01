# 掌柜智库（shopkeeper_brain）

基于 LangGraph + Milvus + MongoDB + MinIO 的门店知识库问答项目，包含**知识导入流程**与**查询问答流程**两条主链路。

## 目录结构

```text
shopkeeper_brain/
├── docker-compose.yml          # MinIO / MongoDB / Milvus(etcd, standalone, Attu)
├── knowledge/
│   ├── .env.example            # 环境变量模板（复制为 .env 并填入自己的密钥）
│   ├── requirements.txt        # Python 依赖
│   ├── api/                    # FastAPI 导入、查询路由
│   ├── front/                  # import.html / chat.html 前端页面
│   ├── processor/
│   │   ├── import_process/     # 导入流程：entry → pdf_to_md / md_img → document_split
│   │   │                       #   → item_name_recognition → bge_embedding → import_milvus
│   │   └── query_process/      # 查询流程：item_name_confirm → 三路并行检索
│   │                           #   (vector_search / hyde_search / web_search_mcp)
│   │                           #   → join → rrf → rerank → answer_output
│   ├── prompts/                # 提示词模板
│   ├── schema/                 # 请求与任务模型
│   └── utils/                  # LLM / VLM / BGE-M3 / MinIO / Milvus / MongoDB 客户端与工具
├── start_services.bat          # Windows 启动 Docker 服务
├── run_import.bat              # Windows 运行导入流程
└── run_query.bat               # Windows 运行查询流程
```

## 快速启动

### 1. 启动基础服务

```bash
docker compose up -d
```

服务端口：

| 服务 | 地址 | 说明 |
|---|---|---|
| MinIO API | http://localhost:9000 | 账号/密码 `minioadmin` / `minioadmin` |
| MinIO Console | http://localhost:9001 | 对象存储管理界面 |
| MongoDB | localhost:27017 | 聊天历史与任务数据 |
| Milvus | http://localhost:19530 | 向量数据库 |
| Milvus Attu | http://localhost:7000 | 向量库可视化界面 |

> MongoDB 映射端口为 `27017:27017`，若需局域网访问请在系统防火墙放行该端口。

### 2. 配置环境变量

```bash
cp knowledge/.env.example knowledge/.env
```

在 `knowledge/.env` 中至少填入：

- `DASHSCOPE_API_KEY` / `OPENAI_API_KEY`：阿里云百炼 API Key（LLM、VLM、MCP 联网搜索共用）
- `OPENAI_API_BASE`：DashScope OpenAI 兼容地址
- BGE-M3 与 Reranker 本地模型路径（`BGE_M3_PATH`、`BGE_RERANKER_LARGE`）

> 本项目仓库**不包含 .env**，请勿把真实密钥提交到 Git。

### 3. 安装依赖

```bash
python -m pip install -r knowledge/requirements.txt
```

PDF 转 Markdown 使用 MinerU 2.x（`pdf_to_md.py` 中调用隔离虚拟环境的解释器）；若不使用 PDF 导入可跳过。

### 4. 运行导入流程

```bash
cd shopkeeper_brain
python -m knowledge.processor.import_process.main_graph
```

导入产物：

- Milvus 商品名集合 `kb_item_names_v1`
- Milvus 切片集合 `kb_chunks_v1`（1024 维 dense + sparse 混合向量）

### 5. 运行查询流程

```bash
cd shopkeeper_brain
python -m knowledge.processor.query_process.main_graph
```

也可单独运行某个节点，例如：

```bash
python -m knowledge.processor.query_process.nodes.item_name_confirm
python -m knowledge.processor.query_process.nodes.vector_search
python -m knowledge.processor.query_process.nodes.hyde_search
python -m knowledge.processor.query_process.nodes.web_search_mcp
```

## 常见问题

- **Milvus 报 `collection on recovering`**：Docker 重启后集合正在恢复，等待 `Attu` 中两个集合状态变为 `Loaded` 后重试。
- **`Fail connecting to server on localhost:19530`**：确认 Docker Desktop 已启动且 `milvus-standalone` 健康。
- **MCP 联网搜索 405**：阿里云 WebSearch MCP 端点使用 Streamable HTTP，需使用 `MCPServerStreamableHttp`；鉴权失败时节点会降级返回空结果，不影响主流程。
