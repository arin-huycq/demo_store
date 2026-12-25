from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Source(StrEnum):
    FAQ = "FAQ"
    CACHE = "CACHE"
    BUSINESS = "BUSINESS"
    RAG = "RAG"
    GENERAL = "GENERAL"


@dataclass(frozen=True)
class ChatMessage:
    message_id: UUID
    role: str
    content: str


@dataclass(frozen=True)
class ChatRequest:
    request_id: UUID
    attempt: int
    conversation_id: UUID
    assistant_code: str
    question: str
    history: tuple[ChatMessage, ...]


@dataclass(frozen=True)
class RouteDecision:
    source: Source
    answer: str | None = None
    context: tuple[str, ...] = ()
    chunk_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class ModelUsage:
    operation: str
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class ChatReply:
    source: Source
    content: str
    usage: tuple[ModelUsage, ...]
    chunk_ids: tuple[int, ...] = ()
