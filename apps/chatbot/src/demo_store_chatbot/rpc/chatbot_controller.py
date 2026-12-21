import asyncio
import logging

import grpc

from ..general.errors import EmptyReplyError, ProviderError
from ..general.service import GeneralAnswerService
from ..generated.chatbot.v1 import chatbot_pb2 as messages
from ..generated.chatbot.v1 import chatbot_pb2_grpc as chatbot_api
from .mapping import to_general_request, to_response

logger = logging.getLogger(__name__)

# Giá trị thử local. Chừa thời gian để gRPC gửi kết quả về client.
MAX_GENERATION_SECONDS = 10.0
RESPONSE_RESERVE_SECONDS = 0.05


class ChatbotController(chatbot_api.ChatbotServiceServicer):
    def __init__(self, answer_service: GeneralAnswerService) -> None:
        self._answer_service = answer_service

    # gRPC truyền theo vị trí: message đã giải mã trước, context của RPC sau.
    async def GenerateReply(
        self,
        incoming_message: messages.GenerateReplyRequest,
        call_context: grpc.aio.ServicerContext,
    ) -> messages.GenerateReplyResponse:
        loop = asyncio.get_running_loop()
        started = loop.time()
        try:
            general_request = to_general_request(incoming_message)
        except ValueError as error:
            # Chưa tin cậy request_id và các trường khác khi kiểm tra thất bại.
            logger.warning("status=INVALID_ARGUMENT")
            await call_context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(error))

        remaining = call_context.time_remaining()
        budget = MAX_GENERATION_SECONDS
        if remaining is not None:
            budget = min(budget, remaining - RESPONSE_RESERVE_SECONDS)
        if budget <= 0:
            logger.warning(
                "request_id=%s attempt=%d status=DEADLINE_EXCEEDED",
                incoming_message.request_id,
                incoming_message.attempt,
            )
            await call_context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, "No time left")

        generation_started = loop.time()
        try:
            # Chờ trực tiếp để tín hiệu hủy truyền xuống cả service và provider.
            async with asyncio.timeout(budget):
                print(
                    f"\n[Server] Service={type(self._answer_service).__name__}, "
                    f"Provider={type(self._answer_service._provider).__name__}"
                )
                reply = await self._answer_service.answer(general_request)
            finished = loop.time()
            response = to_response(
                incoming_message,
                reply,
                latency_ms=int((finished - started) * 1000),
                generation_ms=int((finished - generation_started) * 1000),
            )
        except asyncio.CancelledError:
            logger.info(
                "request_id=%s attempt=%d status=CANCELLED latency_ms=%d",
                incoming_message.request_id,
                incoming_message.attempt,
                int((loop.time() - started) * 1000),
            )
            raise
        except TimeoutError:
            code, detail = grpc.StatusCode.DEADLINE_EXCEEDED, "Generation timed out"
        except ProviderError:
            code, detail = grpc.StatusCode.UNAVAILABLE, "Provider unavailable"
        except EmptyReplyError:
            code, detail = grpc.StatusCode.INTERNAL, "Empty reply"
        except Exception:
            # Không gửi nội dung exception từ SDK hoặc dữ liệu hội thoại ra ngoài.
            code, detail = grpc.StatusCode.INTERNAL, "Generation failed"
        else:
            logger.info(
                "request_id=%s attempt=%d status=OK latency_ms=%d",
                incoming_message.request_id,
                incoming_message.attempt,
                response.latency_ms,
            )
            return response

        logger.warning(
            "request_id=%s attempt=%d status=%s latency_ms=%d",
            incoming_message.request_id,
            incoming_message.attempt,
            code.name,
            int((loop.time() - started) * 1000),
        )
        await call_context.abort(code, detail)
