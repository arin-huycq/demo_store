import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from google.genai import types

from demo_store_chatbot.business.classifier import Intent, classify_text
from demo_store_chatbot.chat.models import ChatRequest, Source
from demo_store_chatbot.chat.service import ChatService
from demo_store_chatbot.config import Settings
from demo_store_chatbot.general.errors import ProviderError
from demo_store_chatbot.prompt.builder import Prompt
from demo_store_chatbot.providers.base import Embedding, Overloaded, StorageUnavailable
from demo_store_chatbot.providers.gemini import GeminiProvider
from demo_store_chatbot.providers.ollama_mock import OllamaMock
from demo_store_chatbot.rag.retriever import Chunk, rank

SETTINGS = Settings(provider="ollama_mock")


def question(content="Sơn lót là gì?"):
    return ChatRequest(uuid4(), 1, uuid4(), "general", content, ())


def fake_store():
    store = AsyncMock()
    store.faqs.return_value = []
    store.cached.return_value = None
    store.has_documents.return_value = False
    return store


def test_gemini_without_network():
    async def scenario():
        sdk = SimpleNamespace(
            generate_content=AsyncMock(
                return_value=types.GenerateContentResponse(
                    candidates=[
                        types.Candidate(content=types.Content(parts=[types.Part(text="OK")]))
                    ],
                    model_version="demo-version",
                    usage_metadata=types.GenerateContentResponseUsageMetadata(
                        prompt_token_count=0, candidates_token_count=2, total_token_count=2
                    ),
                )
            ),
            embed_content=AsyncMock(
                return_value=types.EmbedContentResponse(
                    embeddings=[types.ContentEmbedding(values=[0.0, 1.0])],
                )
            ),
        )
        with patch("demo_store_chatbot.providers.gemini.genai.Client") as client:
            client.return_value.aio.models = sdk
            client.return_value.aio.aclose = AsyncMock()
            provider = GeminiProvider(Settings(provider="gemini", gemini_key="test-only"))
            assert client.call_args.kwargs["http_options"].retry_options.attempts == 1
            reply = await provider.generate(
                Prompt("Cách thi công?", source=Source.RAG, context=("A",))
            )
            assert (reply.content, reply.model, reply.prompt_tokens, reply.total_tokens) == (
                "OK",
                "demo-version",
                0,
                2,
            )
            assert sdk.generate_content.call_args.kwargs["contents"].count("Cách thi công?") == 1
            assert (await provider.embed("A")).vector == (0.0, 1.0)
            assert sdk.embed_content.call_args.kwargs["config"].output_dimensionality == 1536
            await provider.close()

    asyncio.run(scenario())


def test_faq_wins_before_cache_without_usage():
    async def scenario():
        store = fake_store()
        store.faqs.return_value = [
            {"assistant": "general", "patterns": "sơn", "id": 2, "priority": 5, "answer": "B"},
            {
                "assistant": "general",
                "patterns": "sơn lót là gì|sơn nền",
                "id": 1,
                "priority": 1,
                "answer": "A",
            },
        ]
        store.cached.return_value = "C"
        provider = OllamaMock()
        service = ChatService(store, provider, SETTINGS)
        reply = await service.answer(question())
        assert (reply.source, reply.content, reply.usage) == (Source.FAQ, "A", ())
        store.cached.assert_not_awaited()
        store.faqs.return_value = []
        service.faq._loaded = None
        await service.faq.refresh()
        assert (await service.answer(question())).source == Source.CACHE
        assert not provider.calls
        store.begin_usage.assert_not_awaited()
        await provider.close()

    asyncio.run(scenario())


def test_rank_filters_real_scores_before_merging():
    assert not rank([Chunk(5, "irrelevant", 0.1)], [], SETTINGS)
    assert not rank([], [Chunk(6, "weak", 0.001)], SETTINGS)
    result = rank([Chunk(1, "a", 0.93), Chunk(2, "b", 0.91)], [Chunk(2, "b", 0.5)], SETTINGS)
    assert [r.id for r in result] == [2, 1]


@pytest.mark.parametrize(
    "text",
    [
        "Đơn hàng của tôi",
        "Mã đơn 1001",
        "ORDER-001",
        "Tài khoản của tôi",
        "abc@demo.invalid",
        "SĐT 0900000000",
    ],
)
def test_private_questions_do_not_use_public_answers(text):
    assert classify_text(text) != Intent.PUBLIC


def test_db_failure_before_and_after_billing():
    async def scenario():
        store = fake_store()
        provider = OllamaMock()
        service = ChatService(store, provider, SETTINGS)
        store.begin_usage.side_effect = StorageUnavailable
        with pytest.raises(StorageUnavailable):
            await service.answer(question())
        assert not provider.calls
        store.begin_usage.side_effect = None
        store.cached.side_effect = StorageUnavailable
        store.cache.side_effect = StorageUnavailable
        store.finish_usage.side_effect = StorageUnavailable
        assert (await service.answer(question())).source == Source.GENERAL
        assert provider.calls == {"/api/chat": 1}
        await provider.close()

    asyncio.run(scenario())


def test_bad_vector_and_failed_generation_are_not_retried():
    async def scenario():
        store = fake_store()
        store.has_documents.return_value = True
        provider = OllamaMock()
        service = ChatService(store, provider, SETTINGS)
        invalid = Embedding((1.0,), provider.name, provider.embedding_model)
        with patch.object(provider, "embed", return_value=invalid), pytest.raises(ValueError):
            await service.answer(question())
        assert not provider.calls
        assert store.finish_usage.await_args.args[1] == "FAILED"
        store.search.return_value = ([], [])
        with patch.object(provider, "generate", side_effect=ProviderError) as generate:
            with pytest.raises(ProviderError):
                await service.answer(question())
            assert generate.await_count == 1
        assert provider.calls == {"/api/embed": 1}
        assert [call.args[1] for call in store.finish_usage.await_args_list] == [
            "FAILED",
            "SUCCESS",
            "FAILED",
        ]
        store.cache.assert_not_awaited()
        await provider.close()

    asyncio.run(scenario())


def test_overload_and_cancellation_release_provider_slot():
    async def scenario():
        provider = OllamaMock(delay=20)
        store = fake_store()
        service = ChatService(store, provider, SETTINGS.model_copy(update={"generation_limit": 1}))
        active = asyncio.create_task(service.answer(question()))
        async with asyncio.timeout(3):
            while not provider.calls:
                await asyncio.sleep(0)
            with pytest.raises(Overloaded):
                await service.answer(question())
            active.cancel()
            with pytest.raises(asyncio.CancelledError):
                await active
            assert store.finish_usage.await_args.args[1] == "CANCELLED"
            provider.delay = 0
            assert (await service.answer(question())).content
        await provider.close()

    asyncio.run(scenario())


def test_rpc_timeout_before_second_provider_call():
    async def scenario():
        provider = OllamaMock()
        store = fake_store()
        store.has_documents.return_value = True
        service = ChatService(
            store, provider, SETTINGS.model_copy(update={"embedding_timeout_s": 0.04})
        )
        cancelled = asyncio.Event()

        async def delayed(text):
            try:
                await asyncio.sleep(5)
            finally:
                cancelled.set()

        with patch.object(provider, "embed", side_effect=delayed) as embed:
            with pytest.raises(TimeoutError):
                await service.answer(question())
            assert embed.await_count == 1
        assert cancelled.is_set()
        store.search.assert_not_awaited()
        assert not provider.calls
        assert store.finish_usage.await_args.args[1] == "UNKNOWN"
        await provider.close()

    asyncio.run(scenario())
