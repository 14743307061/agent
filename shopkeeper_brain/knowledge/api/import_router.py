# -*- coding: utf-8 -*-
"""导入服务：文件上传 + 任务进度查询。

启动：uvicorn knowledge.api.import_router:app --port 8000
"""
import asyncio
import logging
import os
import uuid

from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

from knowledge.processor.import_process.main_graph import run_import_graph
from knowledge.utils.task_util import get_task_status

logger = logging.getLogger(__name__)

app = FastAPI(title="掌柜智库-导入服务")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

TEMP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "..", "processor", "import_process", "temp_dir")
os.makedirs(TEMP_DIR, exist_ok=True)


def _run_import(file_path: str, file_dir: str, task_id: str):
    """后台执行导入图；task_id 用于节点进度上报。"""
    try:
        run_import_graph(file_path, file_dir, task_id=task_id)
    except TypeError:
        # 兼容未提供 task_id 形参的签名
        run_import_graph(file_path, file_dir)
    except Exception as e:
        logger.error(f"导入失败: {e}")


@app.get("/health")
def health():
    return {"status": "ok", "service": "import"}


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    """上传 PDF/MD 并异步导入。"""
    task_id = uuid.uuid4().hex
    suffix = os.path.splitext(file.filename)[1].lower()
    if suffix not in (".pdf", ".md"):
        return {"code": 400, "message": "仅支持 .pdf / .md 文件"}

    save_path = os.path.join(TEMP_DIR, file.filename)
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    loop = asyncio.get_event_loop()
    loop.run_in_executor(None, _run_import, save_path, TEMP_DIR, task_id)
    return {"code": 200, "task_id": task_id, "filename": file.filename}


@app.get("/status/{task_id}")
def status(task_id: str):
    """查询导入任务进度（running/done 节点列表）。"""
    try:
        return {"code": 200, "data": get_task_status(task_id)}
    except Exception:
        return {"code": 200, "data": {"task_id": task_id, "status": "unknown"}}
