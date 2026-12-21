import asyncio

from .errors import ProviderError
from .models import GeneralReply, GeneralRequest


class FakeProvider:
    def __init__(self, content: str, delay: float = 0.0) -> None:
        self._content = content
        self._delay = delay

    async def generate(self, request: GeneralRequest) -> GeneralReply:
        if self._delay > 0:
            await asyncio.sleep(self._delay)

        return GeneralReply(
            content=self._content, provider="test-double", model="demo-model"
        )


class FailingProvider:
    async def generate(self, request: GeneralRequest) -> GeneralReply:
        raise ProviderError("Provider unavailable")
