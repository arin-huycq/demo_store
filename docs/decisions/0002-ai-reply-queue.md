# ADR 0002 · Lưu lượt trả lời AI trong PostgreSQL

**Trạng thái** · Đã áp dụng trong [BE-01](../../specs/chatbot-python/be-01.md), commit `7f0061c`.

## Bối cảnh

Ở mốc `5cf98eb`, listener nhận sự kiện sau commit rồi giao việc trong tiến trình. Nếu JVM dừng trước khi xử lý, không có bản ghi riêng để tìm lại lượt. Transaction bao quanh lời gọi model còn kéo dài thời gian giữ connection và khóa hội thoại. Việc truy vấn tin gần nhất sau khi nhận sự kiện có thể đưa tin gửi sau vào câu trả lời trước.

## Quyết định

1. Ghi tin USER mới và hàng `PENDING` cùng transaction. Cấp thứ tự khi đang giữ khóa ngắn trên hội thoại AI. Dùng ID tin làm khóa chính của yêu cầu.
2. Worker nhận việc bằng [SQL](../../apps/api/src/main/resources/mapper/AiReplyRequestMapper.xml) trong transaction riêng. `NOT EXISTS` giữ thứ tự trong hội thoại, `FOR UPDATE SKIP LOCKED` cho phép worker khác nhận lượt độc lập. [Ràng buộc DB](../../apps/api/src/main/resources/db/be01-ai-reply-requests.sql) giới hạn một lượt đang xử lý cho mỗi hội thoại.
3. Đọc lịch sử đến tin đích rồi commit trước khi gọi AI. Khi có kết quả, kiểm tra lại quyền và phiên xử lý trong transaction ghi. Phát realtime sau commit.
4. Giữ từng câu hỏi là một lượt riêng. Khôi phục lượt chờ sau restart. Chuyển lượt quá hạn sang `FAILED` và loại kết quả trễ. Người dùng có thể gửi tin mới.

## Phương án và hệ quả

- Sự kiện trong bộ nhớ vẫn phù hợp cho các listener sau commit. Chỉ dựa vào sự kiện đó để giao việc sẽ để lại khoảng trống khi tiến trình dừng.
- Gửi trực tiếp vào broker cùng lúc ghi PostgreSQL cần thêm cơ chế đồng bộ giữa hai hệ thống, chẳng hạn transactional outbox. Hàng đợi trong cùng DB cho phép ghi nguyên tử bằng transaction hiện có.
- Polling phát sinh truy vấn khi rảnh và độ trễ nhận việc. Cần theo dõi số lượng, tuổi lượt chờ, số lượt hết hạn và mức sử dụng connection pool.
- Hệ thống bảo đảm tối đa một câu trả lời được lưu cho một tin. Nếu mất kết nối khi gọi model, chi phí đã phát sinh có thể chưa xác định được. Lease giới hạn quyền ghi, còn thời gian chờ mạng do client kiểm soát.

## Kiểm chứng và điều kiện xem xét lại

[Be01IT](../../apps/api/src/test/java/com/quochuy/ai/chat/Be01IT.java) kiểm tra thứ tự, ghi trùng, kết quả muộn và transaction với router giả. Lặp lại kịch bản với RPC `FULL` chậm ở [mốc 2](../../specs/chatbot-python/tasks.md#moc-2). Xem xét điều chỉnh lịch poll hoặc chuyển cơ chế giao việc khi số đo backlog, độ trễ hoặc tải DB vượt mục tiêu vận hành.
