import asyncio
import inspect
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from unittest.mock import AsyncMock, create_autospec
from uuid import uuid4

import grpc  # pyright: ignore[reportMissingModuleSource]
import pytest  # pyright: ignore[reportMissingImports]
from demo_store_chatbot.general.fake_provider import FailingProvider, FakeProvider
from demo_store_chatbot.general.models import GeneralReply, GeneralRequest
from demo_store_chatbot.general.provider import LlmProvider
from demo_store_chatbot.chat.service import ChatService
from demo_store_chatbot.config import Settings
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2 as pb
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2_grpc as rpc
from demo_store_chatbot.rpc import chatbot_controller
from demo_store_chatbot.rpc.server import running_server

CALLER = (("x-demo-service", "store-api"),)
QUESTION = "Gỗ sồi có đặc điểm gì?"
CURRENT_ID = "11111111-1111-4111-8111-111111111111"


def make_request(**changes) -> pb.GenerateReplyRequest:
    """Tạo một lượt chat mới. Test có thể thay từng trường, ví dụ question="chậm"."""
    fields = dict(
        request_id=str(uuid4()),
        attempt=2,
        conversation_id=str(uuid4()),
        assistant_code="general",
        question=QUESTION,
        routing_mode=pb.FULL,
    )
    fields.update(changes)
    return pb.GenerateReplyRequest(**fields)


def message(
    content: str, *, role: pb.MessageRole = pb.USER, message_id: str | None = None
) -> pb.Message:
    """Tạo một tin cũ để đưa vào lịch sử của yêu cầu."""
    if message_id is None:
        message_id = str(uuid4())
    return pb.Message(message_id=message_id, role=role, content=content)


def service_for(provider):
    # Không nạp tài liệu trong test transport. Vẫn chạy qua router FULL.
    store = AsyncMock()
    store.faqs.return_value = []
    store.has_documents.return_value = False
    provider.name = "test-double"
    provider.chat_model = "demo-model"
    provider.embedding_model = "fixture"
    return ChatService(store, provider, Settings(provider="ollama_mock"))


@asynccontextmanager
async def client(provider: LlmProvider) -> AsyncIterator[rpc.ChatbotServiceStub]:
    """Mở server gRPC local và channel của client trong cùng tiến trình test."""
    # Server dùng chính object provider mà test truyền vào. Vì vậy test và
    # provider có thể cùng đọc và bật các Event mà không gửi chúng qua gRPC.
    async with (
        running_server(service_for(provider)) as address,
        grpc.aio.insecure_channel(address) as channel,
    ):
        # async with grpc.aio.insecure_channel(address) as channel:
        # Giá trị yield được gán cho stub trong "async with client(...) as stub".
        # Khi ra khỏi khối, Python đóng channel rồi dừng server, kể cả khi test lỗi.
        yield rpc.ChatbotServiceStub(channel)


def test_generate_reply_round_trip() -> None:
    """Đối chiếu ID, lần xử lý, nội dung, nguồn và thông tin model sau một lượt gRPC."""

    async def scenario() -> None:
        request = make_request()
        async with client(FakeProvider("Gỗ sồi có vân rõ.")) as stub:
            response = await stub.GenerateReply(request, metadata=CALLER, timeout=3)

        assert response.request_id == request.request_id
        assert response.attempt == 2
        assert response.content == "Gỗ sồi có vân rõ."
        assert response.source == pb.GENERAL
        assert len(response.usage) == 1
        usage = response.usage[0]
        assert usage.operation == pb.GENERATION
        assert usage.provider == "test-double"
        assert usage.model == "demo-model"
        assert 0 <= usage.latency_ms <= response.latency_ms
        assert not usage.HasField("prompt_tokens")
        assert not usage.HasField("completion_tokens")
        assert not usage.HasField("total_tokens")

    asyncio.run(scenario())


def test_history_order_and_explicit_zero_tokens() -> None:
    """Giữ đúng thứ tự 19 tin cũ và phân biệt số token bằng 0 với trường vắng mặt."""

    async def scenario() -> None:
        history = [message(f"Tin {i}") for i in range(19)]
        request = make_request(history=history)
        provider = create_autospec(LlmProvider, instance=True)
        provider.generate.return_value = GeneralReply(
            content="OK", provider="mock", model="test", prompt_tokens=0
        )
        async with client(provider) as stub:
            response = await stub.GenerateReply(request, metadata=CALLER, timeout=3)

        provider.generate.assert_awaited_once_with(
            GeneralRequest(question=QUESTION, history=tuple(m.content for m in history))
        )
        assert response.usage[0].HasField("prompt_tokens")
        assert response.usage[0].prompt_tokens == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"request_id": "invalid"}, id="request-id"),
        pytest.param({"conversation_id": ""}, id="conversation-id"),
        pytest.param({"attempt": 0}, id="attempt"),
        pytest.param({"assistant_code": " "}, id="assistant"),
        pytest.param({"question": " \t\n"}, id="question"),
        pytest.param({"routing_mode": pb.ROUTING_MODE_UNSPECIFIED}, id="no-mode"),
        pytest.param({"routing_mode": pb.GENERAL_ONLY}, id="unsupported-mode"),
        pytest.param({"history": [message(" ")]}, id="empty-history-content"),
        pytest.param({"history": [message("A")] * 2}, id="duplicate-id"),
        pytest.param({"history": [message("A") for _ in range(20)]}, id="too-many"),
        pytest.param(
            {"history": [message("A", message_id="bad")]},
            id="history-id",
        ),
        pytest.param(
            {"history": [message("A", role=pb.ASSISTANT)]},
            id="history-role",
        ),
        pytest.param(
            {
                "request_id": CURRENT_ID,
                "history": [message(QUESTION, message_id=CURRENT_ID)],
            },
            id="current-message",
        ),
    ],
)
def test_invalid_request_skips_provider(changes: dict) -> None:
    """Mỗi bộ dữ liệu sai phải bị từ chối trước khi gọi model."""

    async def scenario() -> None:
        provider = create_autospec(LlmProvider, instance=True)
        async with client(provider) as stub:
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await stub.GenerateReply(
                    make_request(**changes), metadata=CALLER, timeout=3
                )
        assert error.value.code() == grpc.StatusCode.INVALID_ARGUMENT
        provider.generate.assert_not_awaited()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("metadata", "status"),
    [
        ((), grpc.StatusCode.UNAUTHENTICATED),
        ((("x-demo-service", "other"),), grpc.StatusCode.PERMISSION_DENIED),
        (CALLER * 2, grpc.StatusCode.PERMISSION_DENIED),
    ],
)
def test_interceptor_rejects_caller_before_service(metadata, status) -> None:
    """Phân biệt thiếu danh tính với sai danh tính. Cả hai đều phải dừng trước provider."""

    async def scenario() -> None:
        provider = create_autospec(LlmProvider, instance=True)
        async with client(provider) as stub:
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await stub.GenerateReply(make_request(), metadata=metadata, timeout=3)
        assert error.value.code() == status
        provider.generate.assert_not_awaited()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("provider", "status"),
    [
        (FakeProvider("   "), grpc.StatusCode.INTERNAL),
        (FailingProvider(), grpc.StatusCode.UNAVAILABLE),
    ],
)
def test_provider_error_mapping(provider: LlmProvider, status: grpc.StatusCode) -> None:
    """Kiểm tra mã gRPC khi provider trả lời rỗng hoặc tạm thời không phục vụ được."""

    async def scenario() -> None:
        async with client(provider) as stub:
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await stub.GenerateReply(make_request(), metadata=CALLER, timeout=3)
        assert error.value.code() == status

    asyncio.run(scenario())


def test_unexpected_error_hides_private_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Kiểm tra lỗi trả về và log không chứa chi tiết riêng tư từ provider."""

    async def scenario() -> None:
        provider = create_autospec(LlmProvider, instance=True)
        provider.generate.side_effect = RuntimeError("private provider data")
        async with client(provider) as stub:
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await stub.GenerateReply(make_request(), metadata=CALLER, timeout=3)
        assert error.value.code() == grpc.StatusCode.INTERNAL
        assert "private provider data" not in error.value.details()
        assert "private provider data" not in caplog.text
        assert QUESTION not in caplog.text
        provider.generate.assert_awaited_once()

    asyncio.run(scenario())


class WaitingProvider:
    """Giữ RPC "chậm" cho đến khi test cho phép trả lời. Các RPC khác trả ngay."""

    def __init__(self) -> None:
        # Mỗi Event là một cờ độc lập, ban đầu là False. Tên do chúng ta đặt.
        # set() bật cờ. await wait() chờ cờ bật, hoặc đi tiếp ngay nếu đã bật.
        # started và cancelled do provider bật để báo cho test.
        self.started = asyncio.Event()
        # release đi theo chiều ngược lại: test bật để provider được tiếp tục.
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()

    async def generate(self, request: GeneralRequest) -> GeneralReply:
        if request.question == "chậm":
            # self ở đây chính là provider trong test. Dòng này cho phép
            # "await provider.started.wait()" bên test hoàn tất.
            self.started.set()
            print(f"[Provider] Đã vào RPC chậm. started={self.started.is_set()}")
            try:
                # Chỉ task xử lý RPC chậm tạm dừng ở đây. Event loop vẫn có
                # thể chạy test và phục vụ RPC nhanh trên cùng channel.
                print(
                    f"[Provider] Chờ test cho phép trả lời. release={self.release.is_set()}"
                )
                await self.release.wait()
                print(f"[Provider] Tiếp tục RPC chậm. release={self.release.is_set()}")
            except asyncio.CancelledError:
                # Cả hai ca của bài 4 đều đến đây trong khi release vẫn là False.
                # Cờ cancelled chỉ báo cho test biết provider đã nhận tín hiệu hủy.
                self.cancelled.set()
                print(
                    "[Provider] Nhận CancelledError khi chờ release. "
                    f"cancelled={self.cancelled.is_set()}, release={self.release.is_set()}"
                )
                # Ném lại để bên gọi xử lý việc hủy. Nếu bỏ raise, code có thể
                # chạy tiếp đến return GeneralReply(...) và báo thành công nhầm.
                raise
        # Trả lại chính câu hỏi để test phân biệt phản hồi của hai RPC.
        return GeneralReply(content=request.question, provider="mock", model="test")


def test_slow_rpc_does_not_block_independent_rpc() -> None:
    """RPC nhanh phải trả lời khi RPC chậm vẫn đang chờ. Sau đó RPC chậm cũng phải xong."""

    async def scenario() -> None:
        provider = WaitingProvider()
        # Giới hạn toàn bộ kịch bản ở 5 giây để test không chờ mãi nếu thiếu tín hiệu.
        # Đây là thời gian tối đa, test có thể hoàn thành sớm hơn nhiều.
        async with asyncio.timeout(5):
            # client() tự bật server, mở channel rồi đưa cho test một stub để gọi RPC.
            async with client(provider) as stub:
                print("\n[Test] Gửi RPC chậm, chưa chờ câu trả lời.")
                slow = stub.GenerateReply(
                    make_request(question="chậm"), metadata=CALLER, timeout=4
                )
                # print("Kiểu dữ liệu:", type(slow))
                # print("Có phải coroutine:", inspect.iscoroutine(slow))
                # print("Có thể await:", inspect.isawaitable(slow))
                # print("File định nghĩa:", inspect.getfile(type(slow)))

                # Chỉ đợi provider báo đã bắt đầu. Nếu await slow ngay bây giờ,
                # test sẽ không tới được dòng release.set() trước khi RPC hết hạn.
                print(
                    "[Test] Sau khi đăng ký RPC chậm. Wait provider báo đã bắt đầu. lúc này provider.release.is_set() =",
                    provider.release.is_set(),
                )
                await provider.started.wait()
                print("[Test] RPC chậm đã bắt đầu. Gửi RPC nhanh trên cùng channel.")
                fast = await stub.GenerateReply(
                    make_request(question="nhanh"), metadata=CALLER, timeout=2
                )

                print(f"[1/3] fast.content = {fast.content!r} (mong đợi 'nhanh')")
                assert fast.content == "nhanh", "RPC nhanh trả sai nội dung"

                # done() là True nếu RPC đã kết thúc, kể cả do lỗi hoặc bị hủy.
                # Kiểm tra trước khi bật release. Lúc này RPC nhanh đã trả lời.
                slow_finished = slow.done()
                print(f"[2/3] slow.done() = {slow_finished} (mong đợi False)")
                assert not slow_finished, "RPC chậm đã kết thúc trước khi test cho phép"

                # Bật đúng cờ mà provider đang chờ ở "await self.release.wait()".
                provider.release.set()
                print(
                    "[Test] Đã bật release. Bây giờ mới chờ câu trả lời của RPC chậm."
                )
                slow_reply = await slow
                print(
                    f"[3/3] slow_reply.content = {slow_reply.content!r} (mong đợi 'chậm')"
                )
                assert slow_reply.content == "chậm", "RPC chậm trả sai nội dung"

    # pytest chạy một hàm test đồng bộ. asyncio.run chạy kịch bản đến khi xong.
    asyncio.run(scenario())


def test_deadline_cancels_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hết thời gian sinh câu trả lời, server hủy việc chờ và gửi lỗi về client."""
    # pytest tự khôi phục giá trị 0.05 sau test. Tạm chừa 0.5 giây cho server
    # gửi lỗi có nội dung riêng trước khi client tự hết hạn.
    monkeypatch.setattr(chatbot_controller, "RESPONSE_RESERVE_SECONDS", 0.5)

    async def scenario() -> None:
        provider = WaitingProvider()
        # 5 giây bảo vệ toàn bộ test, kể cả lúc chờ tín hiệu từ provider.
        async with asyncio.timeout(5):
            async with client(provider) as stub:
                # Client cho RPC 1.5 giây. Controller trừ phần dự phòng nên
                # provider còn khoảng 1 giây. Test không bao giờ bật release.
                rpc_timeout = 1.5
                print(
                    f"\n[Deadline] RPC có {rpc_timeout} giây, server chừa "
                    f"{chatbot_controller.RESPONSE_RESERVE_SECONDS} giây để gửi phản hồi."
                )
                loop = asyncio.get_running_loop()
                started_at = loop.time()
                # Tương tự assertThrows của JUnit. Trả lời thành công ở đây là sai.
                with pytest.raises(grpc.aio.AioRpcError) as error:
                    await stub.GenerateReply(
                        make_request(question="chậm"),
                        metadata=CALLER,
                        timeout=rpc_timeout,
                    )

                # error.value là exception thực tế. Thời gian in ra để quan sát,
                # không dùng làm điều kiện pass vì mỗi máy có độ trễ khác nhau.
                elapsed = loop.time() - started_at
                print(
                    f"[1/3] Client nhận {error.value.code().name} sau {elapsed:.3f} giây."
                )
                assert error.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED

                # Client tự hết hạn cũng có thể cho cùng mã. Kiểm tra thêm lời
                # nhắn từ nhánh except TimeoutError của ChatbotController.
                print(f"[2/3] Chi tiết từ server: {error.value.details()!r}")
                assert error.value.details() == "Generation timed out"

                # Nếu provider chưa nhận CancelledError, test sẽ chờ đến khi
                # giới hạn 5 giây ở trên làm test thất bại.
                await provider.cancelled.wait()
                print(f"[3/3] Provider đã nhận hủy: {provider.cancelled.is_set()}")

    asyncio.run(scenario())


def test_no_time_left_skips_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nếu thời gian cần để gửi phản hồi đã vượt deadline, bỏ qua lời gọi model."""
    monkeypatch.setattr(chatbot_controller, "RESPONSE_RESERVE_SECONDS", 5.0)

    async def scenario() -> None:
        provider = create_autospec(LlmProvider, instance=True)
        async with client(provider) as stub:
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await stub.GenerateReply(make_request(), metadata=CALLER, timeout=3)
        assert error.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED
        provider.generate.assert_not_awaited()

    asyncio.run(scenario())


def test_client_cancel_reaches_provider() -> None:
    """Client chủ động hủy khi provider đang chờ, trước khi RPC hết hạn."""

    async def scenario() -> None:
        provider = WaitingProvider()
        async with asyncio.timeout(5):
            async with client(provider) as stub:
                # Cho RPC 8 giây, dài hơn cả test. Nếu tín hiệu hủy bị mất,
                # test phải thất bại trước khi deadline tự hủy provider.
                print("\n[Client] Gửi RPC có hạn 8 giây. Đợi provider bắt đầu.")
                call = stub.GenerateReply(
                    make_request(question="chậm"), metadata=CALLER, timeout=8
                )
                # Như bài 3, giữ lại call và chỉ đợi tín hiệu started để tránh
                # hủy quá sớm, khi server chưa chạy vào provider.
                await provider.started.wait()

                # True chỉ xác nhận phía client chấp nhận yêu cầu hủy.
                accepted = call.cancel()
                print(f"[1/3] Client gọi call.cancel() và nhận {accepted}.")
                assert accepted, "RPC đã kết thúc trước khi client kịp hủy"

                # Đọc kết quả của chính RPC vừa hủy. Không gửi thêm RPC mới.
                with pytest.raises(asyncio.CancelledError):
                    await call
                print("[2/3] await call phát sinh CancelledError ở client.")

                # Server có thể nhận hủy muộn hơn client. Chờ bằng chứng riêng
                # từ khối except CancelledError của WaitingProvider.generate().
                await provider.cancelled.wait()
                print(f"[3/3] Provider đã nhận hủy: {provider.cancelled.is_set()}")

    asyncio.run(scenario())


def test_graceful_shutdown_finishes_active_rpc() -> None:
    """Khi server bắt đầu dừng, RPC đang xử lý vẫn có thời gian trả lời client."""

    async def scenario() -> None:
        provider = WaitingProvider()
        # Giữ channel mở đến khi server đã dừng và client đọc xong kết quả.
        async with asyncio.timeout(5), AsyncExitStack() as connections:
            async with running_server(
                service_for(provider), grace=2
            ) as address:
                channel = await connections.enter_async_context(
                    grpc.aio.insecure_channel(address)
                )
                stub = rpc.ChatbotServiceStub(channel)
                call = stub.GenerateReply(
                    make_request(question="chậm"), metadata=CALLER, timeout=4
                )
                await provider.started.wait()
                asyncio.get_running_loop().call_soon(provider.release.set)

            assert (await call).content == "chậm"

    asyncio.run(scenario())
