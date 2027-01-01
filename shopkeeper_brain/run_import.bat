@echo off
cd /d "C:\agent\尚硅谷\11.项目掌柜智库\3.代码\初始化\shopkeeper_brain"
"C:\ProgramData\anaconda3\python.exe" -u -m uvicorn knowledge.api.import_router:app --host 127.0.0.1 --port 8000 > import_server.log 2> import_server.err
