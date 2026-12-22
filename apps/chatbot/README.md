# Chatbot Python · Từ Spring Boot đến kiểm thử với pytest

[Thực hành gRPC PY-01](#py-01) · [Ví dụ REST với FastAPI và Spring Boot](#rest-example)

[PY-00](../../specs/chatbot-python/tasks.md) hoàn thành khi một môi trường mới cài được từ `uv.lock`, import được `demo_store_chatbot` và chạy test khi thiếu API key. Mã sinh câu trả lời vẫn ở Spring Boot.

## 1. Chọn Python và uv

Mở PowerShell trong `demo_store/apps/chatbot`. Trên máy này, uv đã được cài riêng vào `.tools`. Khối lệnh dưới đây thêm nó vào `PATH` của phiên PowerShell hiện tại. Nếu máy đã có uv trên `PATH`, chỉ cần chạy `uv --version`.

```powershell
if (Test-Path .\.tools\bin\uv.exe) {
    $env:Path = "$(Resolve-Path .\.tools\bin);$env:Path"
}
uv --version
```

Trên bản clone mới chưa có uv, nếu có Python Launcher và Python 3.12, chạy `py -3.12 -m pip install --no-deps --target .tools uv==0.14.0` một lần rồi chạy lại khối trên. Lần cài đầu cần mạng nếu máy chưa có các gói trong cache.

Trong [pom.xml](../api/pom.xml), `java.version` đặt mức Java 17. Ở đây, [`.python-version`](.python-version) chọn Python 3.12 cho uv, còn `requires-python = ">=3.12"` trong [`pyproject.toml`](pyproject.toml) khai báo mức tối thiểu. Chọn 3.12 vì máy đã có sẵn và đã chạy được các dependency của PY-00. Phiên bản đã kiểm tra là CPython 3.12.10.

## 2. Tách cấu hình, mã nguồn và test

| Bên Java | Bên Python | Lý do |
| --- | --- | --- |
| `pom.xml` | `pyproject.toml` | Khai báo tên, phiên bản, cách đóng gói và cấu hình pytest. |
| `src/main/java` | [`src/demo_store_chatbot/`](src/demo_store_chatbot/__init__.py) | Đặt package dưới `src` để việc đứng tại thư mục dự án chưa đủ cho Python tìm thấy nó. |
| `src/test/java` | [`tests/test_package.py`](tests/test_package.py) | Giữ test ngoài package phân phối. |
| JUnit với `scope=test` | `pytest` trong nhóm `dev` | Bản cài `--no-dev` vẫn import được package mà không cần thư viện test. |

Khi dựng lần đầu, `uv init --bare --package --name demo-store-chatbot --python 3.12 --build-backend uv --vcs none` tạo cấu hình gốc. Mục `[build-system]` chọn `uv_build` để đóng gói mã dưới `src/`. Sau khi tạo mã và test, `uv add --dev pytest --no-sync` khai báo pytest và tạo lockfile trước khi cài. **Bản clone đã có các file này, hãy chạy từ bước 3.**

## 3. Cài đúng phiên bản đã khóa

```powershell
uv sync --locked
```

uv tạo `.venv` nếu chưa có. Hãy hình dung classpath riêng của một module Maven. Ở đây môi trường còn có lệnh `python` riêng và thư mục `site-packages` chứa thư viện đã cài. `uv run` tự chọn môi trường này nên bạn có thể bỏ qua thao tác activate.

`pyproject.toml` cho phép `pytest>=9.2.0`. [`uv.lock`](uv.lock) ghi cụ thể `pytest==9.2.0` cùng các dependency gián tiếp. `--locked` yêu cầu uv báo lỗi nếu cần đổi lockfile. Lưu cả hai file vào Git. [`.gitignore`](.gitignore) loại `.venv`, `.tools` và cache vì có thể tạo lại trên từng máy.

## 4. Kiểm tra import

```powershell
uv run --locked python -I -c "import demo_store_chatbot as chatbot; print(chatbot.__version__)"
```

Kết quả là `0.1.0`. `demo-store-chatbot` là tên bản phân phối mà uv cài, gần với `artifactId`. `demo_store_chatbot` là tên dùng trong mã Python. `as chatbot` đặt tên ngắn trong lệnh này.

Khi import lần đầu trong một tiến trình, Python chạy [`__init__.py`](src/demo_store_chatbot/__init__.py). Dòng `__version__: str = version("demo-store-chatbot")` đọc phiên bản từ metadata đã cài, tránh ghi lặp `0.1.0` trong mã. `str` gợi ý kiểu giống `String` cho IDE và công cụ kiểm tra kiểu. Python không tự từ chối giá trị sai kiểu chỉ vì có chú thích đó.

`-I` loại thư mục hiện tại, `PYTHONPATH` và thư viện cài riêng cho người dùng khỏi đường tìm module. Nhờ vậy lệnh kiểm tra xem môi trường đã cài được package hay chưa.

## 5. Đọc và chạy test

```powershell
uv run --locked pytest -q
uv run --isolated --locked --no-editable --offline pytest -q
```

Trong [bài test](tests/test_package.py), pytest tìm hàm có tên bắt đầu bằng `test_`, tương tự cách JUnit nhận diện `@Test`. `-> None` gần với `void`. pytest truyền vào `monkeypatch` theo tên tham số. Fixture này tạm gỡ hai biến khóa Gemini trước khi import và khôi phục môi trường sau test. `raising=False` cho phép chạy cả khi biến vốn đã thiếu. `assert` kiểm tra chuỗi phiên bản có nội dung.

Lệnh đầu dùng `.venv`. Lệnh sau dùng môi trường tạm, cài bản đóng gói và dùng cache đã tải ở bước 3. Cấu hình `--import-mode=importlib` giúp pytest nạp các file test mà không tự thêm thư mục test vào `sys.path`, danh sách nơi Python tìm module.

**Kết quả đã kiểm tra.** Cả hai lệnh đều trả về `1 passed` với uv 0.14.0 và pytest 9.2.0. Đổi `--offline` thành `--no-cache` để tải lại từ đầu cũng được `1 passed`. Nội dung `uv.lock` giữ nguyên. Không có dữ liệu hội thoại, model, DB hay tiến trình Spring tham gia.

**Tự kiểm tra.** Vì sao đứng tại `apps/chatbot` vẫn có thể gặp `ModuleNotFoundError`? Thử thêm `-S` sau `-I` ở bước 4 để bỏ qua khởi tạo `site-packages`. Lỗi này đã tái hiện được. Bỏ `-S`, lệnh lại in `0.1.0`. Đó là lý do cần cài package vào đúng môi trường trước khi import.

## 6. PY-00A · Kiểm thử GeneralAnswerService

Từ PowerShell trong `demo_store/apps/chatbot`, chạy ba lệnh sau để xem lần lượt các ca của service, riêng ca hủy và toàn bộ test của package.

```powershell
uv run --locked pytest -v tests/test_general_service.py
uv run --locked pytest -v tests/test_general_service.py -k cancelling
uv run --locked pytest -q
```

Mở [test_general_service.py](tests/test_general_service.py) cạnh [service.py](src/demo_store_chatbot/general/service.py). Các test khởi tạo service thật và truyền provider giả qua constructor. Mỗi test đồng bộ dùng `asyncio.run()` để chạy phần bất đồng bộ. Bạn có thể chạy các ca này khi không có Spring, DB hay khóa Gemini.

### Đọc từ JUnit và Mockito sang Python

| Bạn muốn kiểm tra điều gì? | JUnit 5 và Mockito | Trong bài này |
| --- | --- | --- |
| Chuẩn bị dữ liệu cho từng ca | `@BeforeEach` hoặc tham số do JUnit cung cấp | `@pytest.fixture` tạo `general_request` cho từng ca khai báo tham số này. |
| Chạy cùng một phép kiểm tra với nhiều đầu vào | `@ParameterizedTest` và `@MethodSource` | `@pytest.mark.parametrize` chạy riêng từng bộ dữ liệu. Ví dụ `[spaces]` là chuỗi toàn khoảng trắng. |
| So sánh kết quả | `assertEquals` | `assert reply == expected` so sánh các trường của hai dataclass. |
| Mong đợi lỗi | `assertThrows` | `pytest.raises(EmptyReplyError)` báo thất bại nếu service trả về bình thường hoặc ném sai loại lỗi. |
| Cấu hình và xác minh lời gọi | `mock`, `when(...).thenReturn(...)`, `verify` | `create_autospec` tạo mock theo `LlmProvider`. Đặt `generate.return_value` rồi dùng `assert_awaited_once_with` để kiểm tra service đã chờ đúng một lần với request mong đợi. |

### Tại sao phải chờ provider bắt đầu rồi mới hủy?

Nếu hủy ngay sau `create_task()`, test có thể qua trước khi `generate()` chạy. `WaitingProvider` dùng `asyncio.Event` để báo đã vào `generate()`, sau đó chờ một `Future` chưa có kết quả. Test nhận tín hiệu này rồi mới gọi `task.cancel()`.

Hai dòng kiểm tra cuối trả lời hai câu hỏi khác nhau. `pytest.raises(asyncio.CancelledError)` xác nhận bên gọi nhận tín hiệu hủy. `provider.pending_reply.cancelled()` xác nhận việc chờ bên trong provider cũng đã bị hủy. Giới hạn hai giây giúp phát hiện test bị treo. Ca này chỉ kiểm chứng việc hủy trong Python với provider giả.

<a id="py-01"></a>

## 7. PY-01 · Gọi GENERAL qua gRPC

Ở RPC-01, [JUnit](../api/src/test/java/com/quochuy/chatbot/Rpc01IT.java) và Python trao đổi dữ liệu qua file `.bin`. Ở [PY-01](../../specs/chatbot-python/tasks.md), [client mẫu](examples/py01_client.py) gửi một `GenerateReplyRequest` qua mạng local và chờ một `GenerateReplyResponse`. Kiểu gọi một yêu cầu, một phản hồi này gọi là **unary RPC**. Hợp đồng nằm ở [chatbot.proto](../contracts/proto/chatbot/v1/chatbot.proto).

### Gọi thử trước khi đọc code

Mở hai terminal PowerShell trong `demo_store/apps/chatbot`. Chỉ cần Python, uv và các gói đã khóa. Dùng dữ liệu giả. Spring, PostgreSQL, RabbitMQ và Gemini đều có thể tắt.

**Terminal 1** · Chuẩn bị môi trường rồi bật server. Nếu đã có uv trên PATH, có thể thay `.\.tools\bin\uv.exe` bằng `uv`.

```powershell
.\.tools\bin\uv.exe sync --locked
.\.venv\Scripts\python.exe -m demo_store_chatbot.main --delay 1
```

Đợi dòng `ChatbotService listening on 127.0.0.1:50051`. Giữ terminal này mở. `--delay 1` yêu cầu provider giả chờ một giây để bạn quan sát cả ca thành công và hết hạn. Nếu cổng bận, thêm `--port 50052` vào lệnh server và các lệnh client.

**Terminal 2** · Gửi một lượt có `attempt=2`.

```powershell
.\.venv\Scripts\python.exe examples/py01_client.py --attempt 2
```

Đối chiếu dòng `Sending`, phản hồi và log server. Cả ba phải có cùng `request_id` và `attempt`. Kỳ vọng thấy “Gỗ sồi có vân rõ.”, nguồn `GENERAL` và một mục `GENERATION` của `test-double` / `demo-model`. `prompt_tokens present: False` có nghĩa provider chưa báo số token. Mỗi lần chạy client tạo ID mới. Đặt `--attempt 2` chỉ để kiểm tra server trả đúng số lần xử lý đã nhận.

Tiếp theo, chạy từng lệnh dưới đây. Mỗi lệnh cố tình tạo lỗi, client sẽ thoát với mã khác 0.

```powershell
.\.venv\Scripts\python.exe examples/py01_client.py --attempt 0
.\.venv\Scripts\python.exe examples/py01_client.py --no-identity
.\.venv\Scripts\python.exe examples/py01_client.py --timeout 0.2
```

| Thay đổi | Kết quả kỳ vọng | Nơi xử lý |
| --- | --- | --- |
| `--attempt 0` | `INVALID_ARGUMENT` | Mapper từ chối trước khi gọi provider. |
| `--no-identity` | `UNAUTHENTICATED` | Interceptor chặn lời gọi thiếu danh tính giả. |
| `--timeout 0.2` | `DEADLINE_EXCEEDED` | Client chỉ cho 200 ms, trong khi provider chờ 1 giây. Gọi lại với `--timeout 3` để xem server vẫn trả lời. |

Nhấn **Ctrl+C một lần** ở terminal 1. Server ngừng nhận RPC mới và cho các lượt đang chạy tối đa 5 giây để hoàn tất.

### Đọc code theo luồng Spring Boot

| Mở theo thứ tự | Vai trò quen thuộc bên Java | Điều cần thấy trong Python |
| --- | --- | --- |
| [main.py](src/demo_store_chatbot/main.py) · `parse_args` và `main` | `public static void main(String[] args)` và cấu hình `@Bean` | Đọc tham số, tạo event loop, truyền `FakeProvider` vào `GeneralAnswerService` rồi mở gRPC. Cờ `--with-restapi` bật thêm REST. |
| [rpc/server.py](src/demo_store_chatbot/rpc/server.py) · `running_server` | Constructor injection và đăng ký controller | Truyền service vào `ChatbotController`. Hàm `add_ChatbotServiceServicer_to_server` đăng ký handler trước khi mở cổng. |
| [server.py](src/demo_store_chatbot/rpc/server.py) · `LocalCallerInterceptor` | Filter hoặc `HandlerInterceptor` | Đọc metadata `x-demo-service`. Thiếu thì trả `UNAUTHENTICATED`, sai thì trả `PERMISSION_DENIED`. `await continuation(...)` tiếp tục tìm handler. |
| [chatbot_controller.py](src/demo_store_chatbot/rpc/chatbot_controller.py) · `GenerateReply` | Phương thức trong controller | Tên viết hoa khớp với mã sinh từ Protobuf. `self` gần với `this`. `incoming_message` là dữ liệu đầu vào, `call_context` cho biết thời gian còn lại và cho phép kết thúc RPC bằng mã lỗi. |
| [mapping.py](src/demo_store_chatbot/rpc/mapping.py) · `to_general_request` | `@Valid` và DTO mapper | Kiểm tra UUID, attempt, mã trợ lý, câu hỏi, `GENERAL_ONLY` và tối đa 19 tin USER cũ. Loại ID trùng hoặc tin đích trong lịch sử. `GeneralRequest` là [dataclass bất biến](src/demo_store_chatbot/general/models.py), gần với Java `record`. |
| [service.py](src/demo_store_chatbot/general/service.py) · `answer` | Service gọi [GeneralAnswerGenerator](../api/src/main/java/com/quochuy/ai/general/GeneralAnswerGenerator.java) | PY-00A chờ provider và kiểm tra câu trả lời rỗng. Service không cần biết kiểu Protobuf hoặc status gRPC. |
| [mapping.py](src/demo_store_chatbot/rpc/mapping.py) · `to_response` | `GenerateReplyResponse.newBuilder()...build()` | Lấy ID và attempt từ request, nội dung và thông tin model từ reply. `is not None` giữ số token bằng 0 nếu provider gửi giá trị đó. |

### Bài 1 · Đổi tên controller có làm đổi endpoint không?

Lớp `ChatbotController` do chúng ta viết trong [chatbot_controller.py](src/demo_store_chatbot/rpc/chatbot_controller.py) kế thừa `ChatbotServiceServicer` do gRPC sinh ra. [server.py](src/demo_store_chatbot/rpc/server.py) import lớp này, tạo controller và đăng ký với gRPC.

```python
from ..generated.chatbot.v1 import chatbot_pb2_grpc as chatbot_api
from .chatbot_controller import ChatbotController

# Trong running_server
controller = ChatbotController(answer_service)
chatbot_api.add_ChatbotServiceServicer_to_server(controller, server)
```

Python kiểm tra từng tên trong câu lệnh `import` khi nạp module. Giữ tên lớp cũ trong danh sách import sẽ gây `ImportError`, kể cả khi bên dưới chỉ dùng lớp mới.

Biến `controller` có thể đổi tên nếu sửa cả chỗ gán và chỗ sử dụng. [Hàm đăng ký do gRPC sinh](src/demo_store_chatbot/generated/chatbot/v1/chatbot_pb2_grpc.py#L54) nhận object đó qua tham số `servicer` và đọc `servicer.GenerateReply`. Vì vậy hãy giữ tên method `GenerateReply` khi dùng hàm đăng ký này. Client vẫn gọi `/chatbot.v1.ChatbotService/GenerateReply` theo hợp đồng trong `.proto`.

### Bài 2 · Năm tên tự đặt trong một lượt gọi

Mở [client](examples/py01_client.py) cạnh [controller](src/demo_store_chatbot/rpc/chatbot_controller.py). So sánh thêm với [test](tests/test_grpc_server.py) vẫn dùng các tên cũ.

| Tên cũ | Tên trong ví dụ mới | Phần cần giữ khi dùng hợp đồng hiện tại |
| --- | --- | --- |
| `rpc` | `chatbot_api` | `as` đặt bí danh cho module `chatbot_pb2_grpc` trong từng file. Module cung cấp `ChatbotServiceStub`, `ChatbotServiceServicer` và hàm đăng ký. Thư mục `rpc/` chứa code gRPC do chúng ta viết. |
| `pb` | `messages` | Đây là bí danh của `chatbot_pb2`. Trong `messages.GenerateReplyRequest(question=...)`, tên lớp và trường `question` đến từ Protobuf. |
| `service` | `answer_service` | [main.py](src/demo_store_chatbot/main.py) tạo `GeneralAnswerService`, [rpc/server.py](src/demo_store_chatbot/rpc/server.py) truyền nó vào constructor của controller. Controller giữ object đó ở `self._answer_service`, tương tự `this.answerService` trong Java. |
| `request` | `outgoing_message` ở client và `incoming_message` ở server | Protobuf mã hóa dữ liệu. Server giải mã thành một object mới. Hai bên đối chiếu giá trị `request_id`, tên biến chỉ có ý nghĩa trong code mỗi bên. |
| `context` | `call_context` | gRPC tạo `ServicerContext` cho mỗi lượt. Đọc thời gian còn lại qua `call_context.time_remaining()`. |

Trong [mã sinh sẵn](src/demo_store_chatbot/generated/chatbot/v1/chatbot_pb2_grpc.py#L47), lớp cha viết `GenerateReply(self, request, context)`. Trong lớp con, gRPC vẫn tìm `GenerateReply` và truyền hai đối số theo **vị trí**. Sau `self`, giữ thứ tự message trước, context sau. Đảo hai vị trí sẽ làm controller nhận sai đối tượng.

Đối chiếu với cách truyền **theo tên** ở client.

```python
response = await stub.GenerateReply(
    outgoing_message, metadata=metadata, timeout=args.timeout
)
```

Trong `metadata=metadata`, bên trái là tên tham số của thư viện, bên phải là biến cục bộ. Nếu đặt tên biến là `caller_headers` thì viết `metadata=caller_headers`. Tương tự, nếu code Python của bạn từng gọi `running_server(service=...)`, hãy dùng `running_server(answer_service=...)`. Test hiện tại truyền service theo vị trí nên vẫn dùng được cách gọi cũ.

Để tự kiểm chứng, dừng server cũ bằng Ctrl+C rồi chạy lại hai lệnh server và client ở đầu mục 7. Dùng `--attempt 2` để kiểm tra số lần xử lý đi từ client sang server rồi trở về cùng ID. Sau đó chạy riêng `test_generate_reply_round_trip` theo lệnh bên dưới.

### Khi controller gọi service

Đọc kỹ dòng này trong `GenerateReply`.

```python
async with asyncio.timeout(budget):
    reply = await self._answer_service.answer(general_request)
```

- **Luồng thực thi.** Trong [GeneralLlmAnswerGenerator.java](../api/src/main/java/com/quochuy/ai/general/GeneralLlmAnswerGenerator.java), `chatModel.call(...)` giữ thread đang gọi trong lúc chờ. Ở Python, khi [FakeProvider](src/demo_store_chatbot/general/fake_provider.py) đến `await asyncio.sleep(1)`, event loop có thể chạy RPC khác. `async def` tự nó không tạo thread. Nếu đổi thành `time.sleep(1)`, thread của event loop sẽ bị chặn.
- **Deadline.** Client đặt thời hạn cho cả RPC. Server đọc `call_context.time_remaining()`, trừ 50 ms để gửi phản hồi và giới hạn thời gian sinh câu trả lời ở 10 giây, kể cả khi client quên đặt deadline. Nếu đã hết thời gian thì bỏ qua provider. Khi quá hạn trong lúc chờ, `asyncio.timeout` hủy công việc đang chờ rồi phát `TimeoutError` ra ngoài khối.
- **Xử lý lỗi.** Các nhánh `except` gần với `@ExceptionHandler`. `ProviderError` thành `UNAVAILABLE`, câu trả lời rỗng hoặc lỗi bất ngờ thành `INTERNAL`. `await call_context.abort(...)` kết thúc RPC. Khi client chủ động hủy, `raise` chuyển tiếp `CancelledError` để gRPC hoàn tất việc hủy.
- **Vòng đời.** Trong `running_server`, phần trước `yield` khởi động server. Thân `async with` chạy khi server đang phục vụ. Khối `finally` gọi `await server.stop(grace)`, tương tự dọn tài nguyên trong `@PreDestroy`.

### Tự chạy pytest

Từ `apps/chatbot`, chọn một ca trước rồi mở rộng dần. Các test tự mở server thật trên cổng local ngẫu nhiên, dùng provider giả và tự đóng channel cùng server.

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_grpc_server.py::test_generate_reply_round_trip
.\.venv\Scripts\python.exe -m pytest -v -s tests/test_grpc_server.py -k slow_rpc
.\.venv\Scripts\python.exe -m pytest -v tests/test_grpc_server.py
.\.venv\Scripts\python.exe -m pytest -q
```

### Bài 3 · Đọc kết quả của `slow_rpc`

Trong [test_grpc_server.py](tests/test_grpc_server.py), `-k slow_rpc` chọn riêng `test_slow_rpc_does_not_block_independent_rpc`. Thêm `-s` để thấy các dòng `print()` của test và provider. Kết quả `1 passed, 24 deselected` nghĩa là một ca đã đạt và 24 ca còn lại nằm ngoài bộ lọc. Một ca có thể kiểm tra nhiều điều bằng nhiều dòng `assert`.

Test và server chạy trong cùng tiến trình và dùng chung một object `WaitingProvider`. Mỗi `asyncio.Event` là một cờ ban đầu bằng `False`. `set()` bật cờ. `await wait()` nhường quyền cho event loop trong lúc chờ cờ bật. Nếu cờ đã bật thì đi tiếp ngay.

| Tín hiệu | Ai bật? | Ai chờ? |
| --- | --- | --- |
| Đã nhận câu hỏi chậm | Provider gọi `self.started.set()` | Test gọi `await provider.started.wait()` trước khi gửi câu nhanh |
| Được phép trả lời câu chậm | Test gọi `provider.release.set()` sau kiểm tra thứ hai | Provider gọi `await self.release.wait()` |

Đọc ba dòng đánh số khi chạy. `[1/3]` phải hiện `'nhanh'`. **Ngay lúc đó**, `[2/3]` phải hiện `slow.done() = False`. Sau khi test bật `release`, `[3/3]` phải hiện `'chậm'`. Như vậy RPC nhanh đã trả lời ngay trong lúc RPC chậm còn chờ, rồi RPC chậm cũng hoàn tất đúng nội dung.

`async with asyncio.timeout(5), client(provider) as stub:` tương đương hai khối `async with` lồng nhau như trong code. Khối ngoài giới hạn thời gian toàn kịch bản. Khối trong mở server và channel, lấy stub rồi dọn tài nguyên khi thoát. Các mốc 5 giây cho kịch bản, 4 giây cho RPC chậm và 2 giây cho RPC nhanh đều là giới hạn tối đa. Test bật `release` ngay sau khi kiểm tra được thứ tự nên có thể xong trong chưa đầy một giây.

**Câu hỏi tự kiểm tra** · Nếu đặt `await` ngay trước lần gọi `stub.GenerateReply(...)` đầu tiên, dòng nào sẽ không còn cơ hội chạy trước khi RPC hết hạn?

### Bài 4 · Deadline và cancellation

Ở bài 3, test bật `release` để provider trả lời. Trong cả hai ca của bài 4, **`release` luôn là `False`**. Hãy theo dõi điều gì khiến provider thoát khỏi `await self.release.wait()` và client nhận được gì.

Từ `apps/chatbot`, chạy từng lệnh để đọc riêng các dòng `[1/3]`, `[2/3]` và `[3/3]`. Mỗi test tự mở server gRPC và dùng [WaitingProvider](tests/test_grpc_server.py).

```powershell
.\.venv\Scripts\python.exe -m pytest -v -s tests/test_grpc_server.py::test_deadline_cancels_provider
.\.venv\Scripts\python.exe -m pytest -v -s tests/test_grpc_server.py::test_client_cancel_reaches_provider
```

| Quan sát | `test_deadline_cancels_provider` | `test_client_cancel_reaches_provider` |
| --- | --- | --- |
| Ai yêu cầu dừng? | Bộ đếm thời gian trong controller | Client gọi `call.cancel()` sau khi provider báo `started` |
| [1/3] | Client nhận mã `DEADLINE_EXCEEDED` | `call.cancel()` trả về `True` |
| [2/3] | Chi tiết lỗi là `Generation timed out` | `await call` phát sinh `asyncio.CancelledError` ở client |
| [3/3] | Provider đã bật cờ `cancelled` | Provider đã bật cờ `cancelled` |

**Ca 1 · Hết thời gian sinh câu trả lời**

1. Client đặt `timeout=1.5` giây cho toàn RPC. gRPC tính thời điểm hết hạn (deadline). [Controller](src/demo_store_chatbot/rpc/chatbot_controller.py#L38) đọc số giây còn lại khi nhận yêu cầu.
2. `monkeypatch.setattr` tạm tăng thời gian dự phòng gửi phản hồi từ 0,05 lên 0,5 giây. pytest tự khôi phục giá trị cũ sau test. Thời gian cho provider còn khoảng 1 giây, tùy độ trễ. Test in thời gian để quan sát.
3. Khi hết thời gian, `asyncio.timeout(budget)` yêu cầu hủy task đang chờ. Provider nhận `CancelledError` ngay tại `await self.release.wait()`, bật cờ `cancelled` và dùng `raise` để chuyển tiếp tín hiệu hủy.
4. Khi thoát khỏi khối `asyncio.timeout`, Python chuyển tín hiệu hủy do chính bộ đếm đó gây ra thành `TimeoutError`. [Controller](src/demo_store_chatbot/rpc/chatbot_controller.py#L74) trả mã gRPC và chi tiết lỗi. Client tự hết hạn cũng có thể nhận cùng mã, vì vậy test kiểm tra cả nội dung do controller đặt.

**Ca 2 · Client chủ động hủy**

1. Giữ `call` để còn gọi được `call.cancel()`. Chờ `provider.started.wait()` để xác nhận provider đã thực sự bắt đầu. Nếu hủy ngay khi vừa gửi, server có thể chưa nhận RPC.
2. Sau khi hủy, `await call` đọc kết quả của chính lời gọi trước đó. `pytest.raises(asyncio.CancelledError)` kiểm tra kết quả hủy ở phía client. Log của provider có thể xuất hiện trước hoặc sau log này.
3. Phía server vẫn phải chứng minh provider đã nhận hủy. `await provider.cancelled.wait()` chờ cờ mà provider bật trong nhánh `except asyncio.CancelledError`. Giới hạn của test là 5 giây, ngắn hơn deadline RPC 8 giây. Nhờ vậy, nếu tín hiệu hủy không đến được provider, RPC tự hết hạn cũng không làm test đạt nhầm.

**Liên hệ Spring Boot** · `pytest.raises` gần với `assertThrows` của JUnit. Bên Java, `Future.get(timeout, unit)` giới hạn thời gian chờ của bên gọi. Muốn yêu cầu dừng công việc, cần cơ chế hủy như `Future.cancel(true)` và công việc phải hỗ trợ dừng. Ở [BE-01](../../specs/chatbot-python/be-01.md), [AiChatService.processNext](../api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java) chạy trên worker sau khi transaction nhận việc đã kết thúc. Hết thời hạn giữ việc sẽ vô hiệu hóa quyền ghi kết quả. [Lời gọi model đồng bộ](../api/src/main/java/com/quochuy/ai/general/GeneralLlmAnswerGenerator.java#L28) vẫn cần chính sách timeout riêng. Hai test Python chỉ xác nhận provider giả trong tiến trình test đã nhận hủy. Chưa có bằng chứng về việc dừng xử lý hoặc tính phí ở một nhà cung cấp AI thật.

**Giới hạn của bài thực hành** · Server chỉ nghe trên loopback. Metadata `store-api` do client tự khai để mô phỏng danh tính. Xác thực thật, giới hạn dữ liệu và thời hạn tích hợp sẽ chốt ở INT-01. Spring chịu trách nhiệm chọn lịch sử đúng thứ tự và quyền truy cập. Python giữ nguyên thứ tự nhận được. `usage.latency_ms` đo quanh lần gọi service GENERAL gồm một lần chờ provider và bước kiểm tra nội dung. Các kết quả trên là kỳ vọng để bạn tự kiểm chứng. Chưa chạy server, client hoặc pytest cho PY-01.

<a id="rest-example"></a>

## 8. Bật thêm REST cùng gRPC · GET /api/demo/hello

[main.py](src/demo_store_chatbot/main.py) là điểm khởi động chung. Chat luôn đi qua gRPC. Endpoint REST mẫu chỉ trả một câu chào cố định.

### Bước 1 · Đọc thứ tự khởi động

1. Bắt đầu ở `if __name__ == "__main__"` cuối [main.py](src/demo_store_chatbot/main.py). `parse_args()` đọc các cờ, rồi `asyncio.run(main(args))` tạo event loop và chạy coroutine `main`.
2. `main` tạo `FakeProvider` và `GeneralAnswerService`. Lúc này chưa có câu hỏi nào cần trả lời.
3. `async with running_server(...)` đi vào [rpc/server.py](src/demo_store_chatbot/rpc/server.py). Server đăng ký `ChatbotController`, gọi `await server.start()` rồi `yield address`. Đến đây gRPC đã lắng nghe và `main` mới đi tiếp tới `if args.with_restapi`.
4. Khi thiếu cờ, `await shutdown.wait()` giữ khối `async with` mở. Khi có cờ, `await serve_rest()` mở thêm cổng HTTP rồi chờ REST dừng. Cả hai cách chờ đều nhường quyền cho event loop xử lý RPC.
5. Nhấn **Ctrl+C** một lần. Nếu đang bật REST, Uvicorn dừng HTTP. Khi rời `async with`, khối `finally` trong `running_server` dừng gRPC.

### Bước 2 · Tự kiểm tra hai chế độ

Mở hai terminal PowerShell ở `demo_store/apps/chatbot`. Dừng server cũ nếu đang chạy. Tại **terminal 1**, cài thêm nhóm `rest-example` trong [pyproject.toml](pyproject.toml) để có FastAPI và Uvicorn, rồi chạy lần đầu **không có cờ**.

```powershell
.\.tools\bin\uv.exe sync --locked --group rest-example
.\.venv\Scripts\python.exe -m demo_store_chatbot.main
```

Chờ log `ChatbotService listening on 127.0.0.1:50051`. Tại **terminal 2**, thử cả hai lệnh.

```powershell
.\.venv\Scripts\python.exe examples/py01_client.py --attempt 2
curl.exe -i http://127.0.0.1:8000/api/demo/hello
```

Quay lại **terminal 1**, nhấn **Ctrl+C**, chờ tiến trình thoát rồi chạy lần hai **có cờ**.

```powershell
.\.venv\Scripts\python.exe -m demo_store_chatbot.main --with-restapi
```

Chờ thêm log `Uvicorn running on http://127.0.0.1:8000`. Chạy lại **cùng hai lệnh** ở terminal 2 và đối chiếu.

| Tham số | gRPC trên 50051 | REST trên 8000 |
| --- | --- | --- |
| Mặc định | Nhận “Gỗ sồi có vân rõ.” với `attempt=2` | `curl.exe` báo không kết nối được nếu cổng 8000 đang trống. Đây là kết quả mong đợi. |
| `--with-restapi` | Vẫn nhận cùng nội dung và `attempt=2` | HTTP 200 và `Content-Type: application/json` |

Khi bật cờ, hãy đối chiếu nội dung phản hồi REST với JSON sau.

```json
{"message":"Xin chào từ FastAPI!"}
```

Bạn cũng có thể mở [Swagger UI](http://127.0.0.1:8000/docs), chọn `GET /api/demo/hello` rồi bấm **Try it out** và **Execute**. Khi xong, nhấn **Ctrl+C** ở terminal 1. Đợi dòng `Stopping ChatbotService` và dấu nhắc PowerShell quay lại.

Các test ở [test_grpc_server.py](tests/test_grpc_server.py) tự gọi `running_server` với cổng ngẫu nhiên. Phần thực hành hai terminal ở trên kiểm tra thêm bước đọc cờ của `main.py` và mở cổng HTTP.

### Bước 3 · Đọc controller theo cách viết Spring MVC

Mở [rest/server.py](src/demo_store_chatbot/rest/server.py) để xem cách đăng ký router và [rest_controller.py](src/demo_store_chatbot/rest/rest_controller.py) để xem đường dẫn. Trong [CartController.java](../api/src/main/java/com/quochuy/store/controller/CartController.java), Spring ghép đường dẫn chung trên class với đường dẫn trên method. Controller Java tương đương với ví dụ này sẽ có dạng sau.

```java
@RestController
@RequestMapping("/api/demo")
class DemoController {
    @GetMapping("/hello")
    public Map<String, String> hello() {
        return Map.of("message", "Xin chào từ FastAPI!");
    }
}
```

| Trong ví dụ Python | Vai trò |
| --- | --- |
| `APIRouter(prefix="/api/demo")` | Gom các route có cùng đường dẫn gốc như `@RequestMapping`. |
| `@router.get("/hello")` | Ghép thêm `/hello` và chọn HTTP GET như `@GetMapping`. Đổi tên hàm `hello` vẫn giữ nguyên URL. |
| `return {"message": ...}` | FastAPI chuyển `dict` thành JSON, tương tự Spring MVC trả `Map` từ `@RestController`. |
| `app.include_router(router)` | Đăng ký các route với ứng dụng. Trong ví dụ này ta tự đăng ký router. Spring thường tự tìm các controller qua component scan. |
| `uvicorn.Server(config)` và `server.serve()` | Uvicorn phục vụ HTTP, tương tự vai trò của Tomcat nhúng. Nó dùng chung event loop với gRPC. |
