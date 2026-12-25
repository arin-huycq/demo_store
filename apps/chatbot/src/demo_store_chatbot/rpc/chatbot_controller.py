import asyncio
import logging
from time import perf_counter

import grpc

from ..chat.service import ChatService
from ..general.errors import EmptyReplyError, ProviderError
from ..generated.chatbot.v1 import chatbot_pb2 as messages
from ..generated.chatbot.v1 import chatbot_pb2_grpc as chatbot_api
from ..providers.base import Overloaded, StorageUnavailable
from .mapping import to_chat_request, to_response

logger = logging.getLogger(__name__)

# Giá trị thử local. Chừa thời gian để gRPC gửi kết quả về client.
RESPONSE_RESERVE_SECONDS = 0.2


class ChatbotController(chatbot_api.ChatbotServiceServicer):
    def __init__(self, answer_service: ChatService) -> None:
        self._answer_service = answer_service

    # gRPC truyền theo vị trí: message đã giải mã trước, context của RPC sau.
    async def GenerateReply(
        self,
        incoming_message: messages.GenerateReplyRequest,
        call_context: grpc.aio.ServicerContext,
    ) -> messages.GenerateReplyResponse:
        started = perf_counter()
        try:
            chat_request = to_chat_request(incoming_message)
        except ValueError as error:
            # Chưa tin cậy request_id và các trường khác khi kiểm tra thất bại.
            logger.warning("status=INVALID_ARGUMENT")
            await call_context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(error))

        remaining = call_context.time_remaining()
        budget = self._answer_service.settings.timeout_s - (perf_counter() - started)
        if remaining is not None:
            budget = min(budget, remaining - RESPONSE_RESERVE_SECONDS)
        if budget <= 0:
            logger.warning(
                "request_id=%s attempt=%d status=DEADLINE_EXCEEDED",
                incoming_message.request_id,
                incoming_message.attempt,
            )
            await call_context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, "No time left")

        try:
            # Chờ trực tiếp để tín hiệu hủy truyền xuống cả service và provider.
            async with asyncio.timeout(budget):
                reply = await self._answer_service.answer(chat_request)
            finished = perf_counter()
            response = to_response(
                chat_request,
                reply,
                latency_ms=int((finished - started) * 1000),
            )
        except asyncio.CancelledError:
            logger.info(
                "request_id=%s attempt=%d status=CANCELLED latency_ms=%d",
                incoming_message.request_id,
                incoming_message.attempt,
                int((perf_counter() - started) * 1000),
            )
            raise
        except TimeoutError:
            code, detail = grpc.StatusCode.DEADLINE_EXCEEDED, "Generation timed out"
        except Overloaded:
            code, detail = grpc.StatusCode.RESOURCE_EXHAUSTED, "At capacity"
        except StorageUnavailable:
            code, detail = grpc.StatusCode.UNAVAILABLE, "AI storage unavailable"
        except ProviderError:
            code, detail = grpc.StatusCode.UNAVAILABLE, "Provider unavailable"
        except EmptyReplyError:
            code, detail = grpc.StatusCode.INTERNAL, "Empty reply"
        except Exception:  # noqa: BLE001 - Chặn chi tiết nội bộ tại biên RPC.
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
            int((perf_counter() - started) * 1000),
        )
        await call_context.abort(code, detail)
