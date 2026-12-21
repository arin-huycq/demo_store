import asyncio
from unittest.mock import create_autospec

import pytest
from demo_store_chatbot.general.errors import EmptyReplyError, ProviderError
from demo_store_chatbot.general.fake_provider import FailingProvider, FakeProvider
from demo_store_chatbot.general.models import GeneralReply, GeneralRequest
from demo_store_chatbot.general.provider import LlmProvider
from demo_store_chatbot.general.service import GeneralAnswerService


@pytest.fixture
def general_request() -> GeneralRequest:
    return GeneralRequest(question="Gỗ sồi có đặc điểm gì?")


@pytest.mark.parametrize("delay", [0.0, 0.01], ids=["immediate", "delayed"])
def test_answer_returns_provider_reply(
    general_request: GeneralRequest, delay: float
) -> None:
    service = GeneralAnswerService(FakeProvider("Gỗ sồi có vân rõ.", delay=delay))

    reply = asyncio.run(service.answer(general_request))

    assert reply == GeneralReply(
        content="Gỗ sồi có vân rõ.", provider="test-double", model="demo-model"
    )


@pytest.mark.parametrize(
    ("content", "delay"),
    [
        pytest.param("", 0.0, id="empty"),
        pytest.param("   ", 0.0, id="spaces"),
        pytest.param("\t\n", 0.0, id="tab-newline"),
        pytest.param("", 0.01, id="delayed-empty"),
    ],
)
def test_answer_rejects_blank_content(
    general_request: GeneralRequest, content: str, delay: float
) -> None:
    service = GeneralAnswerService(FakeProvider(content, delay=delay))

    with pytest.raises(EmptyReplyError):
        asyncio.run(service.answer(general_request))


def test_answer_propagates_provider_error(general_request: GeneralRequest) -> None:
    service = GeneralAnswerService(FailingProvider())

    with pytest.raises(ProviderError):
        asyncio.run(service.answer(general_request))


def test_answer_awaits_provider_once_with_request(
    general_request: GeneralRequest,
) -> None:
    provider = create_autospec(LlmProvider, instance=True, spec_set=True)
    expected = GeneralReply(content="  Xin chào  ", provider="mock", model="test")
    provider.generate.return_value = expected
    service = GeneralAnswerService(provider)

    reply = asyncio.run(service.answer(general_request))

    provider.generate.assert_awaited_once_with(general_request)
    assert reply == expected


class WaitingProvider:
    """Giữ lời gọi đang chờ để test có thể hủy đúng lúc."""

    def __init__(self) -> None:
        self.started = asyncio.Event()
        loop = asyncio.get_running_loop()
        self.pending_reply: asyncio.Future[GeneralReply] = loop.create_future()

    async def generate(self, request: GeneralRequest) -> GeneralReply:
        self.started.set()
        return await self.pending_reply


def test_cancelling_answer_cancels_provider_wait(
    general_request: GeneralRequest,
) -> None:
    async def scenario() -> None:
        provider = WaitingProvider()
        service = GeneralAnswerService(provider)

        # Giới hạn thời gian để test báo lỗi nếu service không gọi provider.
        async with asyncio.timeout(2):
            task = asyncio.create_task(service.answer(general_request))
            await provider.started.wait()
            task.cancel()

            with pytest.raises(asyncio.CancelledError):
                await task

            assert provider.pending_reply.cancelled()

    asyncio.run(scenario())
