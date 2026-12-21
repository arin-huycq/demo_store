"""Đăng ký controller REST và phục vụ HTTP trên event loop của main.py."""

import asyncio

import uvicorn
from fastapi import FastAPI

from .rest_controller import router


async def serve_rest() -> None:
    app = FastAPI(title="Demo Store REST")
    # Đăng ký GET /api/demo/hello. Hàm hello() chỉ chạy khi có HTTP request.
    app.include_router(router)

    # Uvicorn mở cổng HTTP, tương tự Tomcat nhúng trong Spring Boot.
    # Dùng serve() vì main.py đã tạo event loop bằng asyncio.run().
    config = uvicorn.Config(app, host="127.0.0.1", port=8000)
    server = uvicorn.Server(config)

    # Uvicorn chuyển tiếp Ctrl+C sau khi dừng HTTP. Chạy nó trong task riêng
    # để main nhận tín hiệu hủy tại await, trước khi bắt đầu dọn dẹp gRPC.
    http_task = asyncio.create_task(server.serve())
    await http_task
