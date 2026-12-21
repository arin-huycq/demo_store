from uuid import UUID

from ..general.models import GeneralReply, GeneralRequest
from ..generated.chatbot.v1 import chatbot_pb2 as messages


def _parse_id(value: str, field: str) -> UUID:
    try:
        parsed = UUID(value)
    except ValueError:
        raise ValueError(f"{field} must be a UUID") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field} must use the standard UUID format")
    return parsed


def to_general_request(incoming_message: messages.GenerateReplyRequest) -> GeneralRequest:
    current_id = _parse_id(incoming_message.request_id, "request_id")
    _parse_id(incoming_message.conversation_id, "conversation_id")
    if incoming_message.attempt < 1:
        raise ValueError("attempt must be positive")
    if not incoming_message.assistant_code.strip():
        raise ValueError("assistant_code is required")
    if not incoming_message.question.strip():
        raise ValueError("question is required")
    if incoming_message.routing_mode != messages.GENERAL_ONLY:
        raise ValueError("Only GENERAL_ONLY is supported")
    if len(incoming_message.history) > 19:
        raise ValueError("history accepts at most 19 messages")

    # Cùng câu chữ có thể xuất hiện ở hai lượt. Phân biệt tin bằng UUID.
    seen = {current_id}
    history = []
    for message in incoming_message.history:
        message_id = _parse_id(message.message_id, "history.message_id")
        if message_id in seen:
            raise ValueError("history contains a duplicate or the current message")
        if message.role != messages.USER or not message.content.strip():
            raise ValueError("history requires non-empty USER messages")
        seen.add(message_id)
        history.append(message.content)

    return GeneralRequest(
        question=incoming_message.question,
        assistant_code=incoming_message.assistant_code,
        history=tuple(history),
    )


def to_response(
    incoming_message: messages.GenerateReplyRequest,
    reply: GeneralReply,
    *,
    latency_ms: int,
    generation_ms: int,
) -> messages.GenerateReplyResponse:
    usage = messages.ModelUsage(
        operation=messages.GENERATION,
        provider=reply.provider,
        model=reply.model,
        latency_ms=generation_ms,
    )
    # RPC-01: số 0 có nghĩa khác với trường vắng mặt.
    if reply.prompt_tokens is not None:
        usage.prompt_tokens = reply.prompt_tokens
    if reply.completion_tokens is not None:
        usage.completion_tokens = reply.completion_tokens
    if reply.total_tokens is not None:
        usage.total_tokens = reply.total_tokens

    return messages.GenerateReplyResponse(
        request_id=incoming_message.request_id,
        attempt=incoming_message.attempt,
        content=reply.content,
        source=messages.GENERAL,
        latency_ms=latency_ms,
        usage=[usage],
    )
