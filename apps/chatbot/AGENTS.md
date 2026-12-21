# Python · Service sinh câu trả lời

PY-00 đã có package `demo_store_chatbot`, dùng Python 3.12, uv và pytest. Chưa có server Python. Mã tạo câu trả lời vẫn chạy trong [Spring Boot](../api/AGENTS.md).

Đọc [quy ước chung](../../AGENTS.md), [đặc tả tách service](../../specs/chatbot-python/requirements.md) và [hợp đồng Spring–Python](../../docs/contracts/chatbot-v1.md). Khi chỉ review thiết kế, đối chiếu với [luồng Java hiện tại](../api/docs/ai-domain-summary.md) và nêu quyết định còn mở. Chỉ tạo mã hoặc cài dependency khi được giao triển khai.

## Trách nhiệm dự kiến

- Nhận yêu cầu nội bộ từ Spring, xác thực bên gọi, kiểm tra dữ liệu vào, tạo câu trả lời GENERAL và trả kết quả theo hợp đồng. Spring sở hữu DB hội thoại, quyền người dùng và việc phát tin realtime.
- Đặt phần chuyển đổi HTTP, xử lý yêu cầu và gọi nhà cung cấp LLM ở những nơi có thể kiểm thử độc lập. Dùng mã yêu cầu để đối chiếu log. Chỉ ghi trạng thái, độ trễ và mã lỗi đã lọc.
- Truyền giới hạn thời gian tới lời gọi model. Thống nhất chính sách retry với Spring trước khi bật, vì mỗi lần gọi có thể phát sinh chi phí. Ghi đúng nhà cung cấp và model thực tế.

## Kiểm tra

Từ `apps/chatbot`, chạy các lệnh sau với uv trên `PATH`. Xem [hướng dẫn PY-00](README.md) để dùng uv cục bộ trên Windows. Test package chạy được khi không có API key.

```powershell
uv sync --locked
uv run --locked python -I -c "import demo_store_chatbot as chatbot; print(chatbot.__version__)"
uv run --locked pytest -q
```

Các bước dưới đây áp dụng khi triển khai phần tương ứng.

1. Dùng nhà cung cấp giả lập để kiểm tra thành công, dữ liệu thiếu, nội dung rỗng và timeout. Kiểm tra cả tên trường JSON mà Spring tiêu thụ.
2. Khi chạy tích hợp, dùng dữ liệu hội thoại giả và đối chiếu một yêu cầu qua cả hai service. Ghi rõ mức kiểm tra đã dùng model thật hay giả lập.
3. Khi có scaffold, đối chiếu phiên bản Python, trình quản lý gói, framework và lệnh test với cấu hình thực tế. Ghi các lệnh chạy được vào hướng dẫn app sau lần kiểm tra đầu tiên.
