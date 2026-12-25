from uuid import UUID

from ..chat.models import ChatMessage, ChatReply, ChatRequest
from ..generated.chatbot.v1 import chatbot_pb2 as messages


def _parse_id(value: str, field: str) -> UUID:
    try:
        parsed = UUID(value)
    except ValueError:
        raise ValueError(f"{field} must be a UUID") from None
    if str(parsed) != value.lower():
        raise ValueError(f"{field} must use the standard UUID format")
    return parsed


def to_chat_request(incoming_message: messages.GenerateReplyRequest) -> ChatRequest:
    current_id = _parse_id(incoming_message.request_id, "request_id")
    conversation_id = _parse_id(incoming_message.conversation_id, "conversation_id")
    if incoming_message.attempt < 1:
        raise ValueError("attempt must be positive")
    if not incoming_message.assistant_code.strip():
        raise ValueError("assistant_code is required")
    if not incoming_message.question.strip():
        raise ValueError("question is required")
    if incoming_message.routing_mode != messages.FULL:
        raise ValueError("Only FULL is supported")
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
        history.append(ChatMessage(message_id, "USER", message.content.strip()))

    return ChatRequest(
        current_id,
        incoming_message.attempt,
        conversation_id,
        incoming_message.assistant_code.strip(),
        incoming_message.question.strip(),
        tuple(history),
    )


def to_response(
    request: ChatRequest, reply: ChatReply, *, latency_ms: int
) -> messages.GenerateReplyResponse:
    response = messages.GenerateReplyResponse(
        request_id=str(request.request_id),
        attempt=request.attempt,
        content=reply.content,
        source=messages.AnswerSource.Value(reply.source.value),
        latency_ms=latency_ms,
    )
    for item in reply.usage:
        usage = response.usage.add(
            operation=messages.ModelOperation.Value(item.operation),
            provider=item.provider,
            model=item.model,
            latency_ms=item.latency_ms,
        )
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = getattr(item, field)
            if value is not None:
                setattr(usage, field, value)
    return response
