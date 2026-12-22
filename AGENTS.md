# Demo Store · Quy ước cho tác nhân lập trình

Áp dụng từ gốc repository. Đọc [quy trình đóng góp](CONTRIBUTING.md) và hướng dẫn của từng module bị ảnh hưởng. Giữ các quyết định riêng của ticket trong `specs/` và các quyết định kiến trúc dài hạn trong `docs/decisions/`.

## Phạm vi và nguồn đối chiếu

| Phạm vi | Điểm vào |
| --- | --- |
| React, TypeScript, Vite, SockJS/STOMP | [apps/web](apps/web/AGENTS.md) |
| Java 17, Spring Boot, MyBatis, PostgreSQL | [apps/api](apps/api/AGENTS.md) |
| Python, uv và gRPC | [apps/chatbot](apps/chatbot/AGENTS.md) |
| Giao tiếp Spring–Python | [Schema Protobuf](apps/contracts/proto/chatbot/v1/chatbot.proto), [hợp đồng v1](docs/contracts/chatbot-v1.md) và hướng dẫn của cả hai app |
| Cấu hình và vận hành | [README](README.md), [kiến trúc](docs/architecture.md), [sự cố đã biết](docs/known-issues.md), `infra/`, `deploy/` và `docs/runbooks/` |

`apps/web-nextjs-backup/` lưu phiên bản cũ. Frontend đang phát triển nằm trong `apps/web/`.

## Tiếp nhận thay đổi

1. Kiểm tra nhánh, commit hiện tại và thay đổi sẵn có bằng `git status --short --branch` và `git log -1 --oneline`. Giữ nguyên thay đổi ngoài phạm vi.
2. Nếu nhận mã ticket, tìm trong `specs/` và đối chiếu với yêu cầu được giao. Ví dụ các task chatbot được định nghĩa trong [roadmap](specs/chatbot-python/tasks.md) và [đặc tả](specs/chatbot-python/requirements.md). Khi thiếu ticket bên ngoài, nêu phần thông tin cần bổ sung.
3. Lần theo hành vi hiện tại qua source, cấu hình, mapper và test. Phân biệt tính năng đã có với thiết kế đích. Báo mâu thuẫn giữa các nguồn, làm rõ quyết định nghiệp vụ có thể thay đổi kết quả trước khi triển khai phần đó.
4. Với yêu cầu tiếp nhận, phân tích hoặc review, trình bày bằng chứng theo file và symbol, phạm vi, rủi ro và cách kiểm chứng. Giữ nguyên file. Khi được giao triển khai, giới hạn thay đổi trong ticket và giữ tương thích cho các bên sử dụng.

## Triển khai và kiểm chứng

- Tuân theo quy ước module. Tách thay đổi ngoài phạm vi thành đề xuất riêng. Khi sửa API, sự kiện, schema hoặc giao dịch, kiểm tra đường gọi, nơi tiêu thụ và cách quay lui.
- Bổ sung test phù hợp với hành vi thay đổi. Thực hiện theo phạm vi xác minh được giao. Khi người giao việc tự chạy test, cung cấp lệnh, điều kiện chạy và kết quả kỳ vọng. Xem [ma trận kiểm chứng](CONTRIBUTING.md#verification).
- Với tài liệu, kiểm tra diff, liên kết, tên file và lệnh theo cấu hình hiện tại. Không khởi động ứng dụng chỉ để xác minh thay đổi Markdown.
- Khi bàn giao, nêu file thay đổi, bằng chứng theo tiêu chí nghiệm thu, phần chưa kiểm chứng và rủi ro còn lại. Cập nhật tài liệu liên quan khi hành vi hoặc hợp đồng thay đổi.

## Giới hạn thao tác

- Chỉ stage, commit, push, đổi nhánh hoặc thay đổi lịch sử khi được yêu cầu rõ. Không ghi đè công việc đang có.
- Không tự thay đổi database thật, chạy migration, triển khai hạ tầng hoặc gọi dịch vụ tính phí. Dùng fixture, provider giả và môi trường thử biệt lập.
- Không đưa khóa, mật khẩu, cookie, token, prompt hay dữ liệu khách hàng vào tài liệu, log và kết quả review. Chỉ nêu tên biến cấu hình. Lưu giá trị cục bộ ngoài các file Git theo dõi.
