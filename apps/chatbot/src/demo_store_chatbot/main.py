"""Điểm khởi động chung của PY-01. Đọc từ khối if __name__ ở cuối file."""

import argparse
import asyncio
import logging
import signal
import sys

from .general.fake_provider import FakeProvider
from .general.service import GeneralAnswerService
from .rpc.server import running_server


def parse_args() -> argparse.Namespace:
    """Đọc các tham số sau python -m demo_store_chatbot.main."""
    parser = argparse.ArgumentParser(description="Chatbot PY-01 chạy trên máy local")
    parser.add_argument("--port", type=int, default=50051, help="Cổng gRPC (50051)")
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Số giây FakeProvider chờ trước khi trả lời",
    )
    # store_true nghĩa là vắng cờ thì False, có cờ thì True.
    # argparse đổi dấu gạch ngang thành gạch dưới trong tên thuộc tính.
    parser.add_argument(
        "--with-restapi", action="store_true", help="Bật thêm REST trên cổng 8000"
    )
    return parser.parse_args()


async def main(args: argparse.Namespace) -> None:
    # 2. Tự tạo và truyền dependency qua constructor như khi khai báo @Bean.
    # Đến đây chưa có request nào, FakeProvider.generate() chưa chạy.
    provider = FakeProvider("Gỗ sồi có vân rõ.", delay=args.delay)
    answer_service = GeneralAnswerService(provider)

    # Cờ ban đầu là False. Trên Unix, SIGTERM bật cờ để kết thúc shutdown.wait().
    shutdown = asyncio.Event()
    if sys.platform != "win32":
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, shutdown.set)

    # 3. Cả hai chế độ đều vào đây. running_server đăng ký ChatbotController,
    # mở cổng gRPC rồi mới yield để Python chạy tiếp phần bên trong async with.
    async with running_server(answer_service, port=args.port):
        if args.with_restapi:
            # 4a. Chỉ nạp FastAPI và Uvicorn khi có --with-restapi.
            from .rest.server import serve_rest

            # Trong lúc chờ REST dừng, event loop vẫn xử lý được các RPC.
            await serve_rest()
        else:
            # 4b. Mặc định chỉ có gRPC. Chờ ở đây để giữ server mở.
            # Ctrl+C hủy task main đang chờ, kể cả khi cờ shutdown chưa bật.
            await shutdown.wait()
        # 5. Khi rời async with, kể cả do Ctrl+C, finally trong running_server dừng gRPC.


if __name__ == "__main__":
    # 1. Tương tự public static void main(String[] args) của ứng dụng Spring Boot.
    # asyncio.run tạo một event loop chung cho gRPC và REST (nếu bật).
    args = parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main(args))
    except KeyboardInterrupt:
        # Cho phép dừng bằng Ctrl+C mà không in traceback.
        pass
    except ModuleNotFoundError as error:
        if error.name not in {"fastapi", "uvicorn"}:
            raise
        raise SystemExit(
            "Thiếu thư viện REST. Hãy chạy uv sync --locked --group rest-example"
        ) from None
