from dataclasses import dataclass


@dataclass(frozen=True)
class GeneralRequest:
    question: str
    assistant_code: str = "general"
    history: tuple[str, ...] = ()


@dataclass(frozen=True)
class GeneralReply:
    content: str
    provider: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
