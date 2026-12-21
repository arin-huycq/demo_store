# API · Spring Boot, Java 17 và MyBatis

Áp dụng [quy ước chung](../../AGENTS.md). Đường dẫn Java tính từ `apps/api/src/main/java/com/quochuy/`. Kiểm tra [pom.xml](pom.xml) và cấu hình chung, profile tương ứng trong `src/main/resources/` trước khi thay đổi cách chạy.

## Lần theo request

- **Store** — Đi từ controller trong `store/controller/` tới service, implementation, mapper Java và câu SQL cùng tên trong `src/main/resources/mapper/`. Kiểm tra kiểu tham số, người dùng sở hữu dữ liệu, bộ lọc trạng thái và transaction.
- **Giỏ hàng** — Đối chiếu [CartController](src/main/java/com/quochuy/store/controller/CartController.java), [CartServiceImpl](src/main/java/com/quochuy/store/service/impl/CartServiceImpl.java), [CartMapper](src/main/java/com/quochuy/store/mapper/CartMapper.java) và [SQL](src/main/resources/mapper/CartMapper.xml). So sánh `countItemsByUsername` với `fetchCartByUser` theo [ca tái hiện](../../docs/known-issues.md).
- **Đơn hàng và Stripe** — Xem `OrderServiceImpl`, `PaymentServiceImpl` trong `store/service/impl/`. Phân biệt tạo đơn, tạo phiên thanh toán, webhook và verify. Dùng [tiêu chí Stripe](../../specs/stripe-local/requirements.md) khi kiểm tra.
- **Phiên và quyền** — Đọc [SecurityConfig](src/main/java/com/quochuy/security/config/SecurityConfig.java), `security/filters/`, `security/session/` và controller liên quan. Khi đổi quyền, kiểm tra cả ca được phép và bị từ chối.
- **Hợp đồng** — Trước khi đổi endpoint, trường JSON hay mã lỗi, đối chiếu [web](../web/AGENTS.md) và các nơi tiêu thụ. Với sự kiện, kiểm tra cả nơi phát, nơi nhận và thời điểm commit.

## Hội thoại và AI hiện tại

Xem [tổng quan AI và RAG](docs/ai-domain-summary.md). Phân biệt tin nhắn trong `chat/`, phát realtime trong `websocket/`, thông báo trong `notification/` và xử lý AI trong `ai/`.

1. `ai/chat/listener/MessageCreatedAiListener.java` nhận sự kiện sau commit. Kiểm tra loại hội thoại `USER_AI` và nguồn tin để tránh phản hồi lặp.
2. [AiChatService.generateReply](src/main/java/com/quochuy/ai/chat/service/AiChatService.java) có `@Async`, `@Transactional` và gọi `lockById` trước router. [ConversationMapper.xml](src/main/resources/mapper/ConversationMapper.xml) dùng `FOR UPDATE`. Cần đo thời gian giữ khóa khi chờ LLM. Router chọn FAQ, cache, dữ liệu nghiệp vụ, RAG hoặc GENERAL.
3. `ai/chat/service/AiMessageCommandService.java` ghi tin AI và phát sự kiện. Đối chiếu cả dữ liệu usage khi đổi nhà cung cấp.

## Nếu triển khai đề xuất Python sau khi chốt phạm vi

- Đọc [đặc tả](../../specs/chatbot-python/requirements.md) và [hợp đồng](../../docs/contracts/chatbot-v1.md). Xem `ai/general/GeneralAnswerGenerator.java` là điểm tích hợp dự kiến. Xác định cách truyền ID tin người dùng tới adapter vì interface hiện chỉ nhận `GeneralPrompt`.
- Spring kiểm tra quyền và chọn dữ liệu được gửi. Tách lúc đọc và lúc ghi thành các transaction ngắn. Trong thời gian chờ Python, giải phóng transaction và khóa hàng. Xác minh bằng test có độ trễ, kể cả trường hợp hai tin đến liên tiếp.
- Khi ghi, kiểm tra lại hội thoại và xử lý trường hợp kết quả đến trễ hoặc trùng theo quyết định trong spec. Xác minh số bản ghi và sự kiện sau commit.

## Kiểm tra

Từ `apps/api`, chạy [test Maven](../../AGENTS.md#build-và-kiểm-thử) trên môi trường thử riêng. Đặt cả `GEMINI_API_KEY` và `GEMINI_EMBEDDING_API_KEY` thành giá trị giả trước khi chạy vì [StoreApplicationTests](src/test/java/com/quochuy/store/StoreApplicationTests.java) in cả hai thuộc tính. Test hiện tại chỉ tải Spring context và đọc cấu hình.

Chọn thêm ca kiểm tra theo thay đổi. Với SQL, dùng PostgreSQL thử và đối chiếu bản ghi của đúng người dùng. Với client HTTP, dùng server giả và kiểm tra cả response thành công lẫn timeout. Với sự kiện, kiểm tra số lần ghi và phát sau commit.
