# ADR 0001 · Hợp đồng gRPC cho lượt chat

**Trạng thái** · Đã thống nhất chuyển trực tiếp sang `FULL` theo [lộ trình ba mốc](../../specs/chatbot-python/tasks.md). Quyết định này thay thế phương án tích hợp riêng `GENERAL_ONLY`. [Server FULL](../../apps/chatbot/README.md#py-01) chạy độc lập.

## Bối cảnh

Spring sở hữu tin nhắn và quyền truy cập. Dịch vụ Python cần nhận đúng câu hỏi đã lưu cùng lịch sử được phép sử dụng. Trong luồng hiện tại, mỗi lượt hoàn tất bằng tối đa một tin AI. Việc nhập tài liệu có thể kéo dài, cần theo dõi trạng thái và có yêu cầu phục hồi riêng.

## Quyết định

- Dùng unary `GenerateReply` với một schema Protobuf chung cho Java và Python. Giữ HTTP và WebSocket giữa trình duyệt với Spring.
- Ngay từ lần tích hợp đầu tiên, Spring gửi `GenerateReply(FULL)` sau khi nhận việc và commit. Python chọn FAQ, CACHE, BUSINESS, RAG hoặc GENERAL, dựng prompt và gọi model khi cần. Bỏ qua router, cache và embedding Java cho lượt này.
- Spring chọn dữ liệu được phép gửi và truyền câu hỏi tách khỏi lịch sử. Spring kiểm tra `request_id`, `attempt`, nguồn, nội dung và usage rồi xác minh lại quyền và lease khi ghi. Python quản lý cache và usage chi tiết.
- Áp dụng deadline cho từng RPC và giới hạn số lời gọi đồng thời. Nếu kết quả chưa rõ, không tự gọi model lần hai cho cùng lượt. Chuyển cấu hình về Java chỉ áp dụng cho lượt mới.
- Mốc 2 kết nối gRPC ngược để Spring kiểm tra quyền và cấp dữ kiện đơn. RabbitMQ cho tài liệu lớn và streaming là phần mở rộng. Giữ schema [Protobuf unary](../../apps/contracts/proto/chatbot/v1/chatbot.proto) và số enum đã phát hành.

## Phương án và hệ quả

Phương án chuyển riêng GENERAL vẫn chạy các bước tra cứu và embedding Java trước RPC, đồng thời cần duy trì một cách tích hợp tạm thời. Đi thẳng sang `FULL` cho phép kiểm thử một router Python thống nhất. Đổi lại, Python phải xử lý đủ năm nguồn trước khi nghiệm thu tích hợp, và cả FAQ/CACHE đều chịu thêm độ trễ mạng. Đo p50/p95, thông lượng, tỷ lệ lỗi và chi phí theo nguồn trên cùng bộ dữ liệu trước khi mở rộng.

Giữ luồng Java cũ để đối chiếu và [quay lui](../../specs/chatbot-python/requirements.md#rollback) cho lượt mới. Mỗi lượt chỉ chạy một router. Gỡ mã Java sau khi kiểm tra quyền ghi dữ liệu và diễn tập phục hồi.

HTTP/JSON có thể dùng cho một request và response, nhưng sẽ cần duy trì tương thích kiểu dữ liệu giữa hai bên. Protobuf cung cấp schema chung và mã sinh, đổi lại cả hai build phải quản lý compiler, plugin và phiên bản runtime. Luồng request/reply qua broker cần thêm cơ chế đối chiếu phản hồi và xử lý quá hạn trong khi Spring đã có [hàng đợi bền vững](0002-ai-reply-queue.md).

Kết nối mạng có thể mất sau khi provider nhận yêu cầu. Mỗi lần gọi cần có thông tin đối soát đã lọc. Metadata tự khai của PY-01 chỉ phù hợp với loopback và dữ liệu giả. Xác thực service và giới hạn dữ liệu phải được xác định trước khi mở rộng phạm vi tích hợp.

## Điều kiện xem xét lại

Đánh giá lại khi yêu cầu truyền từng phần, giới hạn độ trễ hoặc mô hình triển khai thay đổi. Mọi mở rộng phải giữ tương thích với [hợp đồng v1](../contracts/chatbot-v1.md) hoặc công bố phiên bản mới.
