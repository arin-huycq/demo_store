import asyncio
import os
import socket
import subprocess
import sys
from argparse import Namespace
from uuid import uuid4

import grpc
import pytest
from sqlalchemy import text

from demo_store_chatbot.business.service import SAFE_REPLY, FakeBusinessContextProvider
from demo_store_chatbot.chat.service import ChatService
from demo_store_chatbot.config import Settings
from demo_store_chatbot.database.connection import database
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2 as pb
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2_grpc as rpc
from demo_store_chatbot.main import main
from demo_store_chatbot.providers.ollama_mock import OllamaMock
from demo_store_chatbot.rpc.server import running_server

pytestmark = pytest.mark.skipif(
    os.environ.get("CHATBOT_ISOLATED") != "1",
    reason="Run tests/run_isolated.py with PostgreSQL + pgvector",
)
CALLER = (("x-demo-service", "store-api"),)


def test_separate_client_process():
    async def exercise():
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = asyncio.create_task(main(Namespace(port=port, delay=0, with_restapi=False)))
        try:
            await asyncio.to_thread(
                subprocess.run,
                [sys.executable, "-m", "examples.check_full", "--port", str(port)],
                check=True,
                timeout=30,
            )
        finally:
            server.cancel()
            with pytest.raises(asyncio.CancelledError):
                await server

    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else asyncio.new_event_loop
    asyncio.run(exercise(), loop_factory=factory)


def test_postgres_full():
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else asyncio.new_event_loop
    asyncio.run(scenario(), loop_factory=factory)


async def scenario():
    settings = Settings()
    provider = OllamaMock()
    context = FakeBusinessContextProvider()
    async with database(settings) as store:
        service = ChatService(store, provider, settings, context)
        await service.faq.refresh()
        async with (
            running_server(service) as address,
            grpc.aio.insecure_channel(address) as channel,
        ):
            stub = rpc.ChatbotServiceStub(channel)

            async def ask(q, source, expected, *, actor=None, assistant="general", previous=None):
                request_id, conversation_id = uuid4(), uuid4()
                if actor:
                    context.turns[request_id, 1, conversation_id] = (actor, "ORDER-001")
                req = pb.GenerateReplyRequest(
                    request_id=str(request_id),
                    conversation_id=str(conversation_id),
                    attempt=1,
                    question=q,
                    assistant_code=assistant,
                    routing_mode=pb.FULL,
                )
                if previous:
                    req.history.add(message_id=str(uuid4()), role=pb.USER, content=previous)
                before = provider.calls.copy()
                reply = await stub.GenerateReply(req, metadata=CALLER, timeout=5)
                assert (
                    reply.source == source
                    and reply.request_id == req.request_id
                    and reply.attempt == 1
                )
                assert [i.operation for i in reply.usage] == expected
                assert provider.calls["/api/embed"] - before["/api/embed"] == expected.count(
                    pb.EMBEDDING
                )
                assert provider.calls["/api/chat"] - before["/api/chat"] == expected.count(
                    pb.GENERATION
                )
                async with store.transaction() as conn:
                    rows = (
                        await conn.execute(
                            text("""
                        SELECT operation,status FROM chatbot_ai.ai_model_usage
                        WHERE request_id=:id ORDER BY call_index
                    """),
                            {"id": request_id},
                        )
                    ).all()
                assert rows == [(pb.ModelOperation.Name(op), "SUCCESS") for op in expected]
                return reply

            both = [pb.EMBEDDING, pb.GENERATION]
            await ask("ChÍnh SÁCH giao HÀNG của shop?", pb.FAQ, [])
            await ask("Son NUOC la gi?", pb.CACHE, [])
            await ask("Chính sách giao hàng?", pb.FAQ, [], previous="Đơn ORDER-001?")
            assert (
                "thanh toán"
                in (
                    await ask("Đơn hàng ORDER-001?", pb.BUSINESS, [pb.GENERATION], actor="A")
                ).content
            )
            for actor in ("B", None):
                denied = await ask("Đơn hàng ORDER-001?", pb.BUSINESS, [], actor=actor)
                assert denied.content == SAFE_REPLY
            await ask("Còn đơn đó?", pb.BUSINESS, [], previous="Đơn hàng ORDER-001?")
            assert "phiếu" in (await ask("Chính sách bảo hành?", pb.RAG, both)).content
            await ask("Cách lăn sơn?", pb.RAG, both)
            await ask("Bảng màu sơn demo", pb.RAG, both)
            await ask("Đổi trả", pb.GENERAL, both)
            await ask("Quy định đổi trả?", pb.GENERAL, both)
            await ask("Vì sao trời xanh?", pb.GENERAL, both)
            await ask("Sơn lót là gì?", pb.GENERAL, both)
            await ask("son lot la gi?", pb.CACHE, [])
            await ask("Sơn lót là gì?", pb.GENERAL, both, previous="Màu nào đẹp?")
            await ask("Sơn lót là gì?", pb.GENERAL, [pb.GENERATION], assistant="other")
            async with store.transaction() as conn:
                await conn.execute(text("UPDATE chatbot_ai.ai_answer_cache SET expires_at=now()"))
            await ask("Sơn lót là gì?", pb.GENERAL, both)
            assert await store.cached("general", "son lot la gi", "old") is None
    await provider.close()
