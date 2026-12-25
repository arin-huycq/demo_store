# Chatbot · Python và gRPC

Áp dụng [quy ước gốc](../../AGENTS.md). Đối chiếu [hướng dẫn API](../api/AGENTS.md) và [hợp đồng v1](../../docs/contracts/chatbot-v1.md) trước khi thay đổi giao tiếp giữa hai service. Xem [README](README.md) để thiết lập môi trường và [lộ trình](../../specs/chatbot-python/tasks.md) để xác định phạm vi từng phiên bản.

## Trách nhiệm từng thành phần

| Điểm vào | Hành vi cần đối chiếu |
| --- | --- |
| [main.py](src/demo_store_chatbot/main.py) | `python -m demo_store_chatbot.main` tạo `ChatService` trên database `chatbot_db`. `--delay` giả lập thời gian chờ của `OllamaMock`. `--with-restapi` chỉ thêm ví dụ HTTP. |
| [rpc/server.py](src/demo_store_chatbot/rpc/server.py) | `grpc.aio` nghe trên loopback, cổng CLI mặc định 50051. `LocalCallerInterceptor` yêu cầu đúng một giá trị `x-demo-service` bằng `store-api`. Đây là danh tính giả cho local. |
| [rpc/chatbot_controller.py](src/demo_store_chatbot/rpc/chatbot_controller.py) | `GenerateReply` kiểm soát thời gian còn lại, truyền hủy xuống service và ánh xạ lỗi gRPC. |
| [rpc/mapping.py](src/demo_store_chatbot/rpc/mapping.py) | Kiểm tra UUID, attempt dương, `FULL`, câu hỏi, mã trợ lý và tối đa 19 tin USER trước câu hỏi. ID lịch sử phải khác nhau và khác ID câu hỏi. Spring chịu trách nhiệm sắp thứ tự và kiểm tra quyền. |
| [chat/service.py](src/demo_store_chatbot/chat/service.py) | Điều phối router, cache, prompt và usage. [OllamaMock](src/demo_store_chatbot/providers/ollama_mock.py) dùng HTTPX MockTransport trong tiến trình. |

## Hợp đồng và kiểm tra

- Dùng [chatbot.proto](../contracts/proto/chatbot/v1/chatbot.proto) chung với Maven. Mã trong `src/demo_store_chatbot/generated/` là đầu ra sinh tự động. Không chỉnh tay hoặc tạo thêm bản sao hợp đồng.
- [Client Python mẫu](examples/py01_client.py) gửi `FULL`. [Mốc 1](../../specs/chatbot-python/tasks.md#moc-1) xử lý cả năm nguồn. Trả đúng `request_id`, `attempt`, nguồn và danh sách usage, kể cả danh sách rỗng. Phân biệt token vắng mặt với số 0. Giữ log ở mức ID, trạng thái, độ trễ và mã lỗi đã lọc.
- Spring sở hữu hội thoại, quyền, ghi tin và realtime. Chỉ dùng dữ liệu giả cho thử nghiệm local. Spring tích hợp `FULL` và `GetOrderContext` ở [mốc 2](../../specs/chatbot-python/tasks.md#moc-2). Quyền ghi dữ liệu AI và luồng nhập tài liệu chuyển ở [mốc 3](../../specs/chatbot-python/tasks.md#moc-3).
- Kiểm tra bằng [test hợp đồng](tests/test_rpc_contract.py), [test server](tests/test_grpc_server.py) và [client mẫu](README.md#py-01). Phân biệt kiểm tra trong Python với xác minh tích hợp có Spring. Ghi rõ phạm vi từng kết quả theo [hướng dẫn đóng góp](../../CONTRIBUTING.md#verification).
