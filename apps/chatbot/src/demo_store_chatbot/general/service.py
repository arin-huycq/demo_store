from .errors import EmptyReplyError
from .models import GeneralReply, GeneralRequest
from .provider import LlmProvider


class GeneralAnswerService:
    def __init__(self, provider: LlmProvider) -> None:
        self._provider = provider

    async def answer(self, request: GeneralRequest) -> GeneralReply:
        result = await self._provider.generate(request)
        if not result.content.strip():
            raise EmptyReplyError("Provider returned an empty reply")

        return result
