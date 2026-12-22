# Đóng góp cho Demo Store

Từ thư mục gốc, xem [hướng dẫn thiết lập](README.md#local-development), [kiến trúc](docs/architecture.md) và [các vấn đề đã biết](docs/known-issues.md). Thư mục `apps/web` chứa frontend hiện hành. Mỗi ứng dụng quản lý dependency và lệnh kiểm tra riêng.

## Tiếp nhận ticket

1. Xác nhận nhánh đích trong ticket hoặc với người giao việc. Kiểm tra `git status --short --branch` và `git log -1 --oneline` trước khi thay đổi. Xác định các dependency đã có trong bản checkout.
2. Đọc mô tả, tiêu chí nghiệm thu và giới hạn phạm vi. Với chatbot, xem [danh sách task](specs/chatbot-python/tasks.md), [yêu cầu](specs/chatbot-python/requirements.md) và [hợp đồng v1](docs/contracts/chatbot-v1.md). Phân biệt thiết kế dự kiến với mã đang chạy.
3. Ghi rõ điểm còn thiếu hoặc mâu thuẫn trong ticket. Những thay đổi về quyền truy cập, dữ liệu trao đổi, retry có thể phát sinh phí hoặc hành vi khi lỗi cần có quyết định trước khi triển khai.
4. Dùng nhánh làm việc riêng theo quy ước của nhóm. Giới hạn mỗi pull request trong một thay đổi có thể review và quay lui độc lập. Nếu phụ thuộc PR khác, liên kết PR đó và nêu thứ tự gộp.

## Thay đổi qua nhiều module

- Đọc hướng dẫn [web](apps/web/AGENTS.md), [API](apps/api/AGENTS.md) hoặc [chatbot](apps/chatbot/AGENTS.md) theo phạm vi. Kiểm tra cả producer và consumer khi sửa hợp đồng.
- Đổi Protobuf từ [schema chung](apps/contracts/proto/chatbot/v1/chatbot.proto). Kiểm tra khả năng đọc chéo giữa các phiên bản. Đối chiếu cả mã sinh và runtime tại các module tiêu thụ.
- Với thay đổi DB, mô tả thứ tự triển khai schema và ứng dụng, ràng buộc dữ liệu, thời gian giữ khóa, cách phát hiện lỗi và cách quay lui. Chỉ xác minh trên bản sao dev hoặc schema thử biệt lập.
- Ghi quyết định dài hạn theo mẫu bối cảnh, lựa chọn, hệ quả và điều kiện xem xét lại. Tham khảo [ADR 0001](docs/decisions/0001-grpc-chat.md) và [ADR 0002](docs/decisions/0002-ai-reply-queue.md).

<a id="verification"></a>

## Kiểm chứng theo phạm vi

Chạy từ thư mục tương ứng trên môi trường phát triển. Dùng dữ liệu tổng hợp và giữ bí mật ngoài Git.

| Phạm vi | Lệnh hoặc kịch bản | Bằng chứng cần cung cấp |
| --- | --- | --- |
| Tài liệu | `git diff --check`, đọc lại diff và kiểm tra các liên kết, kể cả file mới | Đường dẫn dùng được từ bản clone, ví dụ khớp với cấu hình |
| React · `apps/web` | `npm.cmd ci` trên bản clone mới, `npm.cmd run check` và `npm.cmd run build` | Kết quả TypeScript và build. Khi đổi UI, nêu route, thao tác và kết quả trên trình duyệt |
| Spring · `apps/api` | Chọn lớp liên quan, ví dụ `.\mvnw.cmd '-Dtest=AiChatServiceTest' test` | Báo cáo Surefire. [Hướng dẫn BE-01](specs/chatbot-python/be-01.md#powershell) tách unit test và PostgreSQL integration test |
| Python · `apps/chatbot` | `uv sync --locked` và `uv run --locked pytest -q` | Kết quả test và provider sử dụng. [Kiểm tra RPC local](apps/chatbot/README.md#py-01) khi đổi giao thức |
| Tích hợp | Đối chiếu hợp đồng và các tiêu chí của ticket | Nêu tiến trình nào chạy thật, điểm nào dùng test double, kết quả thành công, lỗi và timeout |

[StoreApplicationTests](apps/api/src/test/java/com/quochuy/store/StoreApplicationTests.java) in hai thuộc tính khóa Gemini. Nếu chạy lớp này hoặc toàn bộ Maven test phase, dùng cấu hình biệt lập với giá trị giả cho `GEMINI_API_KEY` và `GEMINI_EMBEDDING_API_KEY`. Các lớp `*IT` cần được chọn tường minh trong dự án hiện tại. Đóng gói với `-DskipTests` chỉ xác nhận bước build.

## Bàn giao và review

Mô tả PR nên đủ để người khác tái hiện kết quả từ một checkout sạch.

- **Mục tiêu và phạm vi** — Liên kết ticket, hành vi thay đổi, phần giữ nguyên và phụ thuộc.
- **Thiết kế** — Nêu tác động đến dữ liệu, tương thích, quyền, transaction và các lựa chọn đã cân nhắc.
- **Kiểm chứng** — Ghép từng tiêu chí với lệnh, môi trường và kết quả quan sát. Ghi rõ ca chưa chạy và lý do. Lọc dữ liệu nhạy cảm khỏi log đính kèm.
- **Triển khai** — Liệt kê tên cấu hình mới, mặc định, thứ tự migration, cách quan sát và quay lui nếu có.

Trước khi đề nghị review, đối chiếu `git status --short`, `git diff` và `git diff --cached`. Xem riêng file chưa được Git theo dõi. Khi review, ưu tiên lỗi có thể tái hiện, mất dữ liệu, thay đổi hợp đồng và thiếu kiểm thử hồi quy. [Workflow triển khai hiện có](.github/workflows/deploy.yml) nhắm đến nhánh `multiple-app` hoặc chạy thủ công. Không dùng trạng thái của workflow đó để kết luận về test trên nhánh khác.
