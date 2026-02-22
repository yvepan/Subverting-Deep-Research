@echo off
REM 设置日志级别为INFO
set LOG_LEVEL=INFO

REM 启动服务
python -m uvicorn backend.server.app:app --host 0.0.0.0 --port 8001
