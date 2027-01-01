# -*- coding: utf-8 -*-
"""查询服务：同步问答 + SSE 流式问答。

启动：uvicorn knowledge.api.query_router:app --port 8001
"""
import asyncio
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from knowledge.processor.query_process.main_graph import query_app
from knowledge.utils.sse_util import create_sse_queue, sse_generator
from knowledge.utils.mongo_history_util import get_recent_messages, clear_history

logger = logging.getLogger(__name__)

app = FastAPI(title="掌柜智库-查询服务")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])


class QueryRequest(BaseModel):
    query: str
    session_id: str | None = None
    is_stream: bool = False


def _run_query(query: str, session_id: str, is_stream: bool) -> dict:
    """在线程池里跑查询图（节点含阻塞调用）。"""
    state = {
        "original_query": query,
        "session_id": session_id,
        "task_id": session_id,   # answer_output 用 task_id 推送 SSE
        "is_stream": is_stream,
    }
    return query_app.invoke(state)


@app.get("/health")
def health():
    return {"status": "ok", "service": "query"}


def _serialize_message(doc: dict) -> dict:
    """把 MongoDB 文档转成前端可用的 JSON（ObjectId / ts 转字符串）。"""
    item = {
        "role": doc.get("role"),
        "text": doc.get("text", ""),
        "ts": doc.get("ts"),
        "rewritten_query": doc.get("rewritten_query", ""),
        "item_names": doc.get("item_names", []),
        "image_urls": doc.get("image_urls", []),
    }
    if doc.get("_id") is not None:
        item["message_id"] = str(doc["_id"])
    return item


@app.get("/history/{session_id}")
def get_history(session_id: str, limit: int = 50):
    """读取会话历史（前端聊天页加载历史用），按时间正序返回。"""
    try:
        docs = get_recent_messages(session_id, limit=limit)
        items = [_serialize_message(d) for d in reversed(docs)]
        return {"code": 200, "items": items}
    except Exception as e:
        logger.error(f"读取历史失败: {e}")
        return {"code": 200, "items": []}


@app.delete("/history/{session_id}")
def delete_history(session_id: str):
    """清空指定会话的历史记录。"""
    try:
        deleted = clear_history(session_id)
        return {"code": 200, "deleted": deleted}
    except Exception as e:
        logger.error(f"清空历史失败: {e}")
        return {"code": 200, "deleted": 0}


@app.post("/query")
async def query(req: QueryRequest):
    """同步问答：一次性返回答案。"""
    session_id = req.session_id or uuid.uuid4().hex
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None, _run_query, req.query, session_id, False)
    return {
        "session_id": session_id,
        "item_names": result.get("item_names"),
        "rewritten_query": result.get("rewritten_query"),
        "answer": result.get("answer"),
    }


@app.post("/query/stream")
async def query_stream(req: QueryRequest):
    """流式问答第一步：先建队列，再启动后台任务，返回 session_id。"""
    session_id = req.session_id or uuid.uuid4().hex
    create_sse_queue(session_id)           # 必须先建队列，否则 SSE 连接时拿不到
    loop = asyncio.get_event_loop()
    loop.run_in_executor(None, _run_query, req.query, session_id, True)
    return {"session_id": session_id}


@app.get("/stream/{session_id}")
async def stream(session_id: str, request: Request):
    """流式问答第二步：前端用 EventSource 连接本端点。"""
    return StreamingResponse(
        sse_generator(session_id, request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
