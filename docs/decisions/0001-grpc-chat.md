# ADR 0001 · Hợp đồng gRPC cho lượt chat

**Trạng thái** · Đã chọn kiến trúc. [Protobuf](../../apps/contracts/proto/chatbot/v1/chatbot.proto) và [server Python thử nghiệm](../../apps/chatbot/README.md#py-01) đã có. Tích hợp client Spring nằm trong [BE-02](../../specs/chatbot-python/tasks.md#be-02).

## Bối cảnh

Spring sở hữu tin nhắn và quyền truy cập. Dịch vụ Python cần nhận đúng câu hỏi đã lưu cùng lịch sử được phép sử dụng. Trong luồng hiện tại, mỗi lượt hoàn tất bằng tối đa một tin AI. Việc nhập tài liệu có thể kéo dài, cần theo dõi trạng thái và có yêu cầu phục hồi riêng.

## Quyết định

- Dùng unary `GenerateReply` với một schema Protobuf chung cho Java và Python. Giữ HTTP và WebSocket giữa trình duyệt với Spring.
- Triển khai từng bước qua `GENERAL_ONLY`. Router Java quyết định nhánh, Spring truyền câu hỏi và các tin có cấu trúc. Spring xác minh `request_id` và `attempt` trước khi ghi kết quả. Chuyển toàn bộ router sang Python thuộc giai đoạn `FULL`.
- Áp dụng deadline cho từng RPC và giới hạn số lời gọi đồng thời. Nếu kết quả chưa rõ, không tự gọi model lần hai cho cùng lượt. Chuyển cấu hình về Java chỉ áp dụng cho lượt mới.
- Dành RabbitMQ cho thiết kế nhập tài liệu nền có mã job và sự kiện kết quả. Luồng chat không phụ thuộc vào việc triển khai hàng đợi nhập tài liệu.

## Phương án và hệ quả

HTTP/JSON có thể dùng cho một request và response, nhưng sẽ cần duy trì tương thích kiểu dữ liệu giữa hai bên. Protobuf cung cấp schema chung và mã sinh, đổi lại cả hai build phải quản lý compiler, plugin và phiên bản runtime. Luồng request/reply qua broker cần thêm cơ chế đối chiếu phản hồi và xử lý quá hạn trong khi Spring đã có [hàng đợi bền vững](0002-ai-reply-queue.md).

Kết nối mạng có thể mất sau khi provider nhận yêu cầu. Mỗi lần gọi cần có thông tin đối soát đã lọc. Metadata tự khai của PY-01 chỉ phù hợp với loopback và dữ liệu giả. Xác thực service và giới hạn dữ liệu phải được xác định trước khi mở rộng phạm vi tích hợp.

## Điều kiện xem xét lại

Đánh giá lại khi yêu cầu truyền từng phần, giới hạn độ trễ hoặc mô hình triển khai thay đổi. Mọi mở rộng phải giữ tương thích với [hợp đồng v1](../contracts/chatbot-v1.md) hoặc công bố phiên bản mới.
