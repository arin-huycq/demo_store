import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import grpc  # type: ignore[import-not-found]  # pyright: ignore[reportMissingImports]

from ..chat.service import ChatService
from ..generated.chatbot.v1 import chatbot_pb2_grpc as chatbot_api
from .chatbot_controller import ChatbotController

logger = logging.getLogger(__name__)


class LocalCallerInterceptor(grpc.aio.ServerInterceptor):
    """Danh tính giả cho bài tập unary trên loopback, chưa xác thực service thật."""

    async def intercept_service(self, continuation, handler_call_details):
        metadata = handler_call_details.invocation_metadata or ()
        callers = [value for key, value in metadata if key == "x-demo-service"]
        if callers == ["store-api"]:
            return await continuation(handler_call_details)

        async def reject(_raw_body: bytes, call_context: grpc.aio.ServicerContext) -> None:
            if not callers:
                code, detail = grpc.StatusCode.UNAUTHENTICATED, "Missing caller"
            else:
                code, detail = grpc.StatusCode.PERMISSION_DENIED, "Caller not allowed"
            logger.warning("status=%s", code.name)
            await call_context.abort(code, detail)

        return grpc.unary_unary_rpc_method_handler(reject)


@asynccontextmanager
async def running_server(
    answer_service: ChatService, *, port: int = 0, grace: float = 5.0
) -> AsyncIterator[str]:
    """Mở gRPC khi vào async with và dừng gRPC khi ra khỏi khối đó."""
    server = grpc.aio.server(
        interceptors=[LocalCallerInterceptor()],
        maximum_concurrent_rpcs=answer_service.settings.rpc_limit,
        options=[("grpc.so_reuseport", 0)],
    )
    # Đăng ký nơi nhận RPC. Chỉ khi client gọi thì gRPC mới chạy GenerateReply.
    controller = ChatbotController(answer_service)
    chatbot_api.add_ChatbotServiceServicer_to_server(controller, server)
    # port=0 để hệ điều hành cấp cổng còn trống cho từng test.
    bound_port = server.add_insecure_port(f"127.0.0.1:{port}")
    address = f"127.0.0.1:{bound_port}"
    # start() hoàn tất ngay khi gRPC sẵn sàng nhận RPC.
    await server.start()
    try:
        logger.info(
            "ChatbotService listening on %s (controller=%s)",
            address,
            type(controller).__name__,
        )
        # main.py tiếp tục chạy bên trong async with. Test dùng "as address"
        # để biết phải kết nối client vào cổng nào.
        yield address
    finally:
        # Khi thoát khối, ngừng nhận RPC mới và cho RPC đang chạy tối đa grace giây.
        logger.info("Stopping ChatbotService (grace=%ss)", grace)
        await server.stop(grace)
