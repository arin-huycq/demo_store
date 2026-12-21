# Làm việc với Codex và Claude Code trong Demo Store

Mở thư mục `demo_store` chứa `.git`, `apps/` và [AGENTS.md](../../AGENTS.md). Nếu mở thư mục cha `spring-react`, hãy nêu rõ trong prompt “Làm việc trong demo_store, đọc demo_store/AGENTS.md trước”. Các ví dụ bên dưới tính từ gốc repo.

## Cách chọn tài liệu

- **Quy ước dùng chung** nằm trong [AGENTS.md gốc](../../AGENTS.md). Mỗi `CLAUDE.md` trong bộ này nhập `@AGENTS.md` cùng thư mục. Khi đổi quy ước, sửa một lần trong `AGENTS.md` tương ứng.
- **Chi tiết từng app** nằm trong hướng dẫn [web](../../apps/web/AGENTS.md), [API](../../apps/api/AGENTS.md) và [Python dự kiến](../../apps/chatbot/AGENTS.md). Chọn theo phạm vi công việc. Khi cần hiểu luồng xuyên ứng dụng, xem [kiến trúc](../architecture.md).
- **Hành vi đã quan sát** nằm trong [vấn đề đã biết](../known-issues.md). **Cách vận hành** nằm trong `docs/runbooks/`. **Kỳ vọng và cách nghiệm thu** nằm trong `specs/`. Đọc thêm `docs/contracts/` khi thay đổi giao tiếp giữa các service.

## Thử bằng ba yêu cầu độc lập

Mỗi prompt nêu mục tiêu, phạm vi và kết quả cần nhận. Có thể dùng ngay ba ví dụ này mà không thay đổi mã hay dữ liệu.

### 1. Truy nguyên lỗi giỏ hàng

> Chỉ phân tích. Vì sao badge giỏ hàng hiện 3 trong khi /cart hiện 1 với cùng tài khoản có ACTIVE = 1 và LOCKED = 2? Lần theo hai request từ React tới SQL. Nêu bằng chứng, kỳ vọng và điều chưa xác minh. Không sửa file hay dữ liệu.

Đối chiếu kết quả với [ca đã ghi](../known-issues.md). Câu trả lời cần giải thích cách đếm của hai truy vấn và tách riêng câu hỏi vì sao giỏ chuyển sang LOCKED.

### 2. Kiểm tra điều kiện chạy Stripe

> Dựa vào cấu hình và mã hiện tại, hướng dẫn cách xác định checkout dừng trước hay sau create-session. Chỉ nêu tên biến và dấu hiệu quan sát được, không in giá trị. Chưa khởi động dịch vụ hay tạo giao dịch.

Đối chiếu [runbook](../runbooks/stripe-local.md) với [tiêu chí Stripe](../../specs/stripe-local/requirements.md). Việc thấy form thanh toán chưa chứng minh webhook hoặc verify đã thành công.

### 3. Review đề xuất tách chatbot

> Đối chiếu spec chatbot-python và hợp đồng chatbot-v1 với mã Java. So sánh tách riêng GENERAL với tách cả router và RAG. Nêu dữ liệu cần truyền, ranh giới transaction, nguy cơ trả lời trùng và câu hỏi cần tôi chốt. Chỉ phân tích, chưa sửa file.

Đối chiếu [luồng Java](../../apps/api/docs/ai-domain-summary.md), [spec](../../specs/chatbot-python/requirements.md) và [hợp đồng](../contracts/chatbot-v1.md). Kiểm tra xem câu trả lời có phân biệt khóa trong mã với thời gian giữ khóa đã đo hay chưa.

## Từ review đến triển khai

1. **Chốt yêu cầu.** Khi đã chọn phương án, nêu quyết định cụ thể và yêu cầu cập nhật bản nháp hiện có. Ví dụ “Chỉ cập nhật spec chatbot-python và hợp đồng chatbot-v1 theo các quyết định vừa chốt. Ghi rõ câu hỏi còn mở, tiêu chí nghiệm thu và task. Cho tôi xem diff và dừng trước khi coding.”
2. **Giao một task.** Sau khi duyệt, nêu mã task và phạm vi. Ví dụ “Triển khai PY-01 theo spec và hợp đồng đã duyệt, chỉ trong apps/chatbot. Dùng model giả. Chạy test và báo diff cùng kết quả. Chưa làm BE-01.”
3. **Kiểm tra kết quả.** So sánh diff và bằng chứng với từng tiêu chí. Ghi riêng bước chưa thể chạy. Theo bản nháp hiện tại, `PY-01` kiểm tra phía Python, `BE-01` kiểm tra phía Spring, `INT-01` mới kiểm tra luồng qua các ứng dụng.

Với thay đổi nhỏ đã rõ, có thể giao sửa trực tiếp trong prompt. Ví dụ “Đổi chữ Trợ lý AI trên nút mở widget trong ChatLauncher thành Tư vấn AI. Giữ nguyên tiêu đề cửa sổ chat và trang /chat. Kiểm tra các vị trí này sau khi đăng nhập và báo diff.”
