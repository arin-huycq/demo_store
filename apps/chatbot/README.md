# Chatbot · Dịch vụ gRPC cho GENERAL

Dịch vụ cung cấp unary RPC `chatbot.v1.ChatbotService/GenerateReply` trên loopback. Phiên bản PY-01 dùng `FakeProvider` và hỗ trợ `GENERAL_ONLY`. Client mẫu gọi trực tiếp Python. Spring quản lý dữ liệu hội thoại và quyền người gửi. Trạng thái tích hợp theo từng phiên bản nằm trong [roadmap](../../specs/chatbot-python/tasks.md).

[Hợp đồng v1](../../docs/contracts/chatbot-v1.md#generate-reply) · [Schema Protobuf](../contracts/proto/chatbot/v1/chatbot.proto) · [Quy ước module](AGENTS.md)

## Môi trường

Dùng Python 3.12 và uv. Các lệnh PowerShell dưới đây chạy từ `apps/chatbot`. Dependency trong [pyproject.toml](pyproject.toml) được khóa bằng [uv.lock](uv.lock). Server giả không cần khóa model, PostgreSQL, RabbitMQ hoặc tiến trình Spring.

```powershell
uv sync --locked
uv run --locked pytest -q
```

Mã Protobuf đã sinh nằm trong [generated/chatbot/v1](src/demo_store_chatbot/generated/chatbot/v1/). Thay đổi trường hoặc enum tại schema chung. [Test Protobuf](tests/test_rpc_contract.py) kiểm tra serialization trong Python. [Rpc01IT](../api/src/test/java/com/quochuy/chatbot/Rpc01IT.java) kiểm tra Java và Python đọc dữ liệu qua file.

<a id="py-01"></a>

## Chạy và kiểm tra RPC

Mở hai terminal tại `apps/chatbot`. Terminal thứ nhất khởi động [server](src/demo_store_chatbot/main.py) với độ trễ giả một giây.

```powershell
uv run --locked python -m demo_store_chatbot.main --delay 1
```

Sau khi server báo đang nghe trên `127.0.0.1:50051`, chạy [client](examples/py01_client.py) trong terminal thứ hai.

```powershell
uv run --locked python examples/py01_client.py --attempt 2
```

Kết quả kỳ vọng có cùng `request_id` và `attempt=2`, nguồn `GENERAL` và một mục `GENERATION` của `test-double` / `demo-model`. Lệnh client mặc định đặt timeout 3 giây. Có thể truyền `--port` giống nhau cho cả hai tiến trình để đổi cổng.

| Tham số bổ sung cho client | Kết quả kỳ vọng |
| --- | --- |
| `--attempt 0` | `INVALID_ARGUMENT` trước khi gọi provider |
| `--no-identity` | `UNAUTHENTICATED` do thiếu metadata |
| `--timeout 0.2` | `DEADLINE_EXCEEDED` khi độ trễ server là 1 giây |

Các ca lỗi trả mã thoát khác 0. Dùng Ctrl+C để dừng server. [Vòng đời gRPC](src/demo_store_chatbot/rpc/server.py) cho các RPC đang chạy tối đa 5 giây để kết thúc.

## Giới hạn tích hợp

- Server dùng `add_insecure_port` trên loopback. Metadata `x-demo-service` với giá trị `store-api` mô phỏng danh tính. Chỉ dùng dữ liệu giả trong cấu hình này.
- [Bộ ánh xạ](src/demo_store_chatbot/rpc/mapping.py) yêu cầu UUID hợp lệ, attempt dương, mã trợ lý và câu hỏi có nội dung. Lịch sử tối đa 19 tin USER, không chứa UUID lặp hoặc UUID của câu hỏi. Bên gọi kiểm tra quyền và sắp thứ tự trước khi gửi.
- [Controller](src/demo_store_chatbot/rpc/chatbot_controller.py) giới hạn thời gian xử lý theo deadline còn lại. [Test server](tests/test_grpc_server.py) kiểm tra validation, deadline, cancellation và RPC đồng thời với provider giả.
- `ModelUsage` phân biệt token vắng mặt với số 0. Không ghi nội dung hội thoại, khóa API hoặc thông tin xác thực vào log.

<a id="rest-example"></a>

## Endpoint HTTP tùy chọn

`uv run --locked --group rest-example python -m demo_store_chatbot.main --with-restapi` bật thêm `GET /api/demo/hello` trên `127.0.0.1:8000`. Endpoint này chỉ trả chuỗi cố định. Các yêu cầu chat vẫn dùng gRPC.
