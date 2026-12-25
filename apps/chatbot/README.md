# Chatbot Python · FULL cho cửa hàng sơn

[Thiết kế](../../specs/chatbot-python/moc-1-python-ai.md) · [Quyết định](../../specs/chatbot-python/moc-1-python-ai.md#quyet-dinh) · [Hợp đồng](../../docs/contracts/chatbot-v1.md#generate-reply) · [Roadmap](../../specs/chatbot-python/tasks.md)

Python chạy độc lập trên loopback. [Controller](src/demo_store_chatbot/rpc/chatbot_controller.py) nhận `GenerateReply(FULL)`. [Router](src/demo_store_chatbot/chat/router.py) chọn FAQ, CACHE, BUSINESS, RAG hoặc GENERAL. Spring vẫn chạy router Java đến mốc 2.

## Kiểm tra nhanh trên Windows

Chạy từ `apps/chatbot` với Python 3.12, uv, PostgreSQL có pgvector. Bộ kiểm thử thông thường không cần DB. Hai ca PostgreSQL chạy riêng ở lệnh cuối. Điều chỉnh đường dẫn tới thư mục chứa `initdb.exe` và `pg_ctl.exe` nếu cần.

```powershell
uv sync --locked
uv run --locked pytest -q
$env:CHATBOT_TEST_PG_BIN = 'C:\Program Files\PostgreSQL\18\bin'
uv run --locked python tests/run_isolated.py
```

[Trình kiểm thử](tests/run_isolated.py) tự tạo cụm tạm trên loopback với cổng và mật khẩu ngẫu nhiên. Nó tạo `chatbot_db`, hai role và extension, thử nâng/hạ/nâng migration, nạp dữ liệu tổng hợp, chạy [test PostgreSQL](tests/test_pg_full.py) và [client riêng](examples/check_full.py), rồi dừng cụm và dọn thư mục tạm. Không cần chạy Store, Redis, RabbitMQ, Ollama hoặc Gemini. Không dùng URL trỏ vào DB đang có.

<a id="py-01"></a>

## Chạy server FULL và hỏi thử

Để giữ server mở sau kiểm thử, chuẩn bị một **database dev riêng** tên `chatbot_db` trên PostgreSQL có pgvector. Tạo role đăng nhập `chatbot_migrator` sở hữu database, role `chatbot_app` chỉ nhận quyền DML do migration cấp. Quản trị viên bật extension `vector` ở schema `public` của database này. Kiểm tra hai role không có quyền trên bảng Store. Giữ bí mật kết nối ngoài Git.

1. Cho phiên migration, đặt `CHATBOT_MIGRATION_URL` theo dạng `postgresql+psycopg://…/chatbot_db` với role migration. Chạy `uv run --locked alembic upgrade head` rồi `uv run --locked python -m examples.seed_demo` trên database thử trống. Dữ liệu mẫu chỉ cho `ollama_mock`.
2. Trong phiên server, chỉ cấp `CHATBOT_DATABASE_URL` cho `chatbot_app`. Chạy `uv run --locked python -m demo_store_chatbot.main`. Mặc định nghe trên `127.0.0.1:50051`. Dùng `--port` để đổi cổng hoặc `--delay 1` để giả lập sinh câu chậm một giây.
3. Mở terminal khác tại `apps/chatbot`. Client giữ tên file từ PY-01, nay chỉ gửi FULL. Dùng câu hỏi giả, tránh nhập thông tin thật.

```powershell
uv run --locked python -m examples.py01_client --question "Chính sách giao hàng của shop?"
uv run --locked python -m examples.py01_client --question "Sơn nước là gì?"
uv run --locked python -m examples.py01_client --question "Đơn ORDER-001 đã thanh toán chưa?"
uv run --locked python -m examples.py01_client --question "Chính sách bảo hành sơn?"
uv run --locked python -m examples.py01_client --question "Vì sao trời xanh?"
uv run --locked python -m examples.check_full
```

Trên fixture mới, năm lệnh đầu lần lượt trả FAQ, CACHE, BUSINESS an toàn, RAG và GENERAL. Hai nguồn đầu có usage rỗng. Chỉ bộ test nội bộ đăng ký quyền giả A/B, client bên ngoài không tự cấp được quyền. Mã đơn và trạng thái thanh toán không chứng minh hàng đã giao.

### Đọc code theo một câu hỏi

- [Phân loại](src/demo_store_chatbot/business/classifier.py) dùng quy tắc cục bộ. Câu riêng tư bỏ qua dữ liệu công khai. Mốc 2 sẽ dùng `GetOrderContext` ngược về Spring thay cho [dữ kiện giả](src/demo_store_chatbot/business/service.py).
- [FAQ](src/demo_store_chatbot/faq/matcher.py) nạp mẫu từ PostgreSQL vào RAM. [Cache](src/demo_store_chatbot/cache/policy.py) chỉ dùng chung cho danh sách câu GENERAL đã duyệt và không cần lịch sử. Thử “Sơn lót là gì?” hai lần với hai ID khác nhau để thấy GENERAL rồi CACHE.
- [RAG](src/demo_store_chatbot/rag/retriever.py) lọc điểm trước khi gộp thứ hạng. Nếu đã tạo embedding rồi chuyển GENERAL, kết quả vẫn ghi hai thao tác. [AiStore](src/demo_store_chatbot/database/store.py) dùng SQLAlchemy Core với driver psycopg. Alembic chạy riêng khi thay đổi schema.
- [OllamaMock](src/demo_store_chatbot/providers/ollama_mock.py) mô phỏng [chat](https://docs.ollama.com/api/chat) và [embed](https://docs.ollama.com/api/embed) qua HTTPX MockTransport trong tiến trình. Không mở endpoint Ollama riêng hoặc tải model. [Gemini](src/demo_store_chatbot/providers/gemini.py) chỉ được bật chủ động qua `CHATBOT_PROVIDER=gemini` và `CHATBOT_GEMINI_KEY`. Có thể phát sinh phí. Phải nạp vector đúng model để đánh giá RAG thật.
- [Cấu hình](src/demo_store_chatbot/config.py) dùng tiền tố `CHATBOT_`. [Usage](src/demo_store_chatbot/usage/recorder.py) ghi từng lần gọi. Khi hết hạn, dừng chờ và không tự gửi lại. Thử `--timeout 0.5` với server `--delay 1` và câu GENERAL chưa cache. `--no-identity` trả `UNAUTHENTICATED`, `--attempt 0` trả `INVALID_ARGUMENT`. Danh tính `x-demo-service` chỉ dùng local.

<a id="rest-example"></a>

## Endpoint HTTP tùy chọn

`uv run --locked --group rest-example python -m demo_store_chatbot.main --with-restapi` bật thêm `GET /api/demo/hello` trên `127.0.0.1:8000`. Endpoint này chỉ trả chuỗi cố định. Các yêu cầu chat vẫn dùng gRPC.
