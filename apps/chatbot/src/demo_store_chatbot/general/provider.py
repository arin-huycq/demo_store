from typing import Protocol

from .models import GeneralReply, GeneralRequest


class LlmProvider(Protocol):
    async def generate(self, request: GeneralRequest) -> GeneralReply: ...
