from dataclasses import dataclass
from typing import Protocol

from ..prompt.builder import Prompt


@dataclass(frozen=True)
class Generation:
    content: str
    provider: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class Embedding:
    vector: tuple[float, ...]
    provider: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class LlmProvider(Protocol):
    async def generate(self, request: Prompt) -> Generation: ...


class EmbeddingProvider(Protocol):
    async def embed(self, text: str) -> Embedding: ...


class ModelProvider(LlmProvider, EmbeddingProvider, Protocol):
    name: str
    chat_model: str
    embedding_model: str


class Overloaded(Exception):
    pass


class StorageUnavailable(Exception):
    pass
