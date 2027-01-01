@echo off
rem 掌柜智库一键启动脚本（Windows）
rem 用法：双击本文件，或在终端执行 start_services.bat
rem 注意：两个服务都会加载 torch/BGE-M3，内存小于 8GB 时建议错开启动

chcp 65001 >nul
cd /d %~dp0
set PYTHONUTF8=1
set PY=C:\ProgramData\anaconda3\python.exe

echo [1/3] 启动中间件（Milvus / etcd / MinIO）...
docker compose up -d

echo [2/3] 启动查询服务（端口 8001）...
start "KB-Query-8001" cmd /c "%PY% -u -m uvicorn knowledge.api.query_router:app --host 127.0.0.1 --port 8001 > query_server.log 2>&1"

rem 错开启动，避免两个进程同时加载大模型导致内存不足
echo 等待 60 秒让查询服务先加载模型...
timeout /t 60 /nobreak >nul

echo [3/3] 启动导入服务（端口 8000）...
start "KB-Import-8000" cmd /c "%PY% -u -m uvicorn knowledge.api.import_router:app --host 127.0.0.1 --port 8000 > import_server.log 2>&1"

echo.
echo 服务启动中，首次加载模型约需 1-3 分钟，请稍候再访问：
echo   查询服务健康检查: http://127.0.0.1:8001/health
echo   导入服务健康检查: http://127.0.0.1:8000/health
echo   日志: query_server.log / import_server.log
echo.
pause
