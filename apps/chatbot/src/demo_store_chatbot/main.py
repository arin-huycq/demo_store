"""Chạy Python FULL với chatbot_db riêng và Ollama giả lập mặc định."""

import argparse
import asyncio
import logging
import signal
import sys

from .chat.service import ChatService
from .config import Settings
from .database.connection import database
from .providers.ollama_mock import OllamaMock
from .rpc.server import running_server


def parse_args() -> argparse.Namespace:
    """Đọc các tham số sau python -m demo_store_chatbot.main."""
    parser = argparse.ArgumentParser(description="Chatbot FULL chạy trên máy local")
    parser.add_argument("--port", type=int, default=50051, help="Cổng gRPC (50051)")
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Số giây Ollama giả lập chờ trước khi trả lời",
    )
    # store_true nghĩa là vắng cờ thì False, có cờ thì True.
    # argparse đổi dấu gạch ngang thành gạch dưới trong tên thuộc tính.
    parser.add_argument("--with-restapi", action="store_true", help="Bật thêm REST trên cổng 8000")
    return parser.parse_args()


async def main(args: argparse.Namespace) -> None:
    """Khởi tạo các thành phần dùng chung và quản lý vòng đời server.

    database() cấp AiStore cho toàn bộ phiên chạy. Khi thoát, các khối
    lồng nhau dừng gRPC, đóng provider rồi giải phóng pool kết nối DB.
    """
    settings = Settings()
    # Cờ ban đầu là False. Trên Unix, SIGTERM bật cờ để kết thúc shutdown.wait().
    shutdown = asyncio.Event()
    if sys.platform != "win32":
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, shutdown.set)

    async with database(settings) as store:
        if settings.provider == "gemini":
            from .providers.gemini import GeminiProvider

            provider = GeminiProvider(settings)
        else:
            provider = OllamaMock(args.delay)
        try:
            service = ChatService(store, provider, settings)
            await store.reconcile_pending()
            await service.faq.refresh()
            async with running_server(service, port=args.port):
                if args.with_restapi:
                    from .rest.server import serve_rest

                    await serve_rest()
                else:
                    # gRPC đã start. Chỉ task main chờ ở đây, event loop vẫn xử lý RPC.
                    await shutdown.wait()
        finally:
            await provider.close()


if __name__ == "__main__":
    # 1. Tương tự public static void main(String[] args) của ứng dụng Spring Boot.
    # asyncio.run tạo một event loop chung cho gRPC và REST (nếu bật).
    args = parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("google_genai").setLevel(logging.ERROR)
        loop_factory = (
            asyncio.SelectorEventLoop if sys.platform == "win32" else asyncio.new_event_loop
        )
        asyncio.run(main(args), loop_factory=loop_factory)
    except KeyboardInterrupt:
        # Cho phép dừng bằng Ctrl+C mà không in traceback.
        pass
    except ModuleNotFoundError as error:
        if error.name not in {"fastapi", "uvicorn"}:
            raise
        raise SystemExit(
            "Thiếu thư viện REST. Hãy chạy uv sync --locked --group rest-example"
        ) from None
    except Exception as error:  # noqa: BLE001 - Không in URL, khóa hay lỗi SDK khi khởi động.
        raise SystemExit(
            f"FULL startup/runtime error ({type(error).__name__}). Check config, database and permissions."
        ) from None
