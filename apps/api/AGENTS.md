# API · Spring Boot, Java 17 và MyBatis

Áp dụng [quy ước chung](../../AGENTS.md). Đường dẫn Java tính từ `apps/api/src/main/java/com/quochuy/`. Kiểm tra [pom.xml](pom.xml) và cấu hình chung, profile tương ứng trong `src/main/resources/` trước khi thay đổi cách chạy.

## Lần theo request

- **Store** — Đi từ controller trong `store/controller/` tới service, implementation, mapper Java và câu SQL cùng tên trong `src/main/resources/mapper/`. Kiểm tra kiểu tham số, người dùng sở hữu dữ liệu, bộ lọc trạng thái và transaction.
- **Giỏ hàng** — Đối chiếu [CartController](src/main/java/com/quochuy/store/controller/CartController.java), [CartServiceImpl](src/main/java/com/quochuy/store/service/impl/CartServiceImpl.java), [CartMapper](src/main/java/com/quochuy/store/mapper/CartMapper.java) và [SQL](src/main/resources/mapper/CartMapper.xml). So sánh `countItemsByUsername` với `fetchCartByUser` theo [ca tái hiện](../../docs/known-issues.md).
- **Đơn hàng và Stripe** — Xem `OrderServiceImpl`, `PaymentServiceImpl` trong `store/service/impl/`. Phân biệt tạo đơn, tạo phiên thanh toán, webhook và verify. Dùng [tiêu chí Stripe](../../specs/stripe-local/requirements.md) khi kiểm tra.
- **Phiên và quyền** — Đọc [SecurityConfig](src/main/java/com/quochuy/security/config/SecurityConfig.java), `security/filters/`, `security/session/` và controller liên quan. Khi đổi quyền, kiểm tra cả ca được phép và bị từ chối.
- **Hợp đồng** — Trước khi đổi endpoint, trường JSON hay mã lỗi, đối chiếu [web](../web/AGENTS.md) và các nơi tiêu thụ. Với sự kiện, kiểm tra cả nơi phát, nơi nhận và thời điểm commit.

## Hội thoại và xử lý nền hiện tại (BE-01)

Đối chiếu [luồng AI và RAG](docs/ai-domain-summary.md), [schema chat](docs/chat-schema.md) và [quyết định về hàng đợi](../../docs/decisions/0002-ai-reply-queue.md) khi sửa đường ghi tin hoặc xử lý nền.

1. **Ghi câu hỏi.** [MessageService.sendMessage](src/main/java/com/quochuy/chat/message/service/MessageService.java) khóa ngắn hội thoại AI rồi lưu tin USER mới và `enqueue` vào `ai_reply_requests` trong cùng transaction. Tin AI và chat người với người không tạo lượt. Sự kiện sau commit phục vụ realtime và thông báo.
2. **Nhận việc.** [AiReplyWorker.start](src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java) đăng ký lịch poll và quét hết hạn. [AiChatService.processNext](src/main/java/com/quochuy/ai/chat/service/AiChatService.java) gọi [AiReplyTransactions.claimNext](src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java). [SQL nhận việc](src/main/resources/mapper/AiReplyRequestMapper.xml) kết hợp `NOT EXISTS` theo hội thoại và `FOR UPDATE SKIP LOCKED`. [SQL lịch sử](src/main/resources/mapper/MessageMapper.xml) lấy tối đa 20 tin USER đến hết câu hỏi.
3. **Gọi AI.** Sau khi transaction nhận việc kết thúc, [AiResponseRouter.route](src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java) xét FAQ → CACHE → BUSINESS → RAG → GENERAL. Giữ thời gian chờ model hoặc RPC ngoài transaction, không giữ connection hay row lock.
4. **Ghi kết quả.** `AiReplyTransactions.complete` kiểm tra lại quyền, tin và lượt còn hiệu lực trước khi lưu qua [AiMessageCommandService](src/main/java/com/quochuy/ai/chat/service/AiMessageCommandService.java). Từ chối kết quả muộn hoặc trùng. Lỗi, trả rỗng hoặc hết lease dẫn tới `FAILED` theo [chính sách BE-01](../../specs/chatbot-python/requirements.md#be-01-policy).

Cấu hình worker và quy trình xác minh nằm ở [BE-01](../../specs/chatbot-python/be-01.md). Giữ độc lập thời hạn giữ lượt, timeout của provider và deadline của RPC.

## Giao tiếp với chatbot

- Đọc [hướng dẫn Python](../chatbot/AGENTS.md), [hợp đồng v1](../../docs/contracts/chatbot-v1.md) và [schema dùng chung](../contracts/proto/chatbot/v1/chatbot.proto). Xác định chế độ định tuyến và nguồn dữ liệu theo ticket.
- [pom.xml](pom.xml) đã cấu hình `protobuf-maven-plugin` đọc `../contracts/proto`, sinh message và stub Java. Kiểm tra transport gRPC và cách quản lý channel khi làm client. Giữ duy nhất một nguồn `.proto`.
- Trong [mốc 2](../../specs/chatbot-python/tasks.md#moc-2), điểm tích hợp là `AiChatService.processNext` sau khi nhận việc. Với `FULL`, chuyển [AiReplyWork](src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java) đã lọc sang client gRPC, lấy ID và attempt từ [AiReplyClaim](src/main/java/com/quochuy/ai/chat/model/AiReplyClaim.java). Python chọn cả năm nguồn. Bỏ qua router, cache, embedding và prompt Java cho lượt này. Quay lui về Java chỉ áp dụng cho lượt mới.

## Kiểm chứng và bàn giao

Áp dụng [ma trận kiểm chứng](../../CONTRIBUTING.md#verification) theo thiết lập của module.

- [BE-01](../../specs/chatbot-python/be-01.md#powershell) có lệnh riêng cho unit test và [Be01IT](src/test/java/com/quochuy/ai/chat/Be01IT.java) trên PostgreSQL biệt lập. `mvnw.cmd test` mặc định không bao gồm các lớp `*IT`. [Rpc01IT](src/test/java/com/quochuy/chatbot/Rpc01IT.java) kiểm tra dữ liệu Protobuf qua file.
- [StoreApplicationTests](src/test/java/com/quochuy/store/StoreApplicationTests.java) tắt worker và in hai thuộc tính API key. Dùng `GEMINI_API_KEY` và `GEMINI_EMBEDDING_API_KEY` giả trong môi trường thử biệt lập. Không đính kèm giá trị khóa khi báo cáo.
- Khi đổi SQL, đối chiếu bản ghi đúng người dùng và transaction. Khi đổi client, kiểm tra thành công, lỗi và timeout với server giả. Tách bằng chứng router giả, RPC giả và chạy xuyên các tiến trình.
