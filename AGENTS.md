# Hướng dẫn làm việc trong Demo Store

Đường dẫn dưới đây tính từ gốc `demo_store`. Khi nhận việc, xác định kết quả người dùng muốn, phạm vi được sửa và cách kiểm tra. Đối chiếu với nhánh đang mở. Xem [kiến trúc hiện tại](docs/architecture.md) khi cần lần theo luồng qua nhiều thành phần. Người mới có thể bắt đầu với [các prompt thực hành](docs/ai/START-HERE.md).

## Cấu trúc repo

- `apps/web` là frontend React 18, React Router và Vite. Điểm vào nằm ở `src/main.tsx`, các route ở `src/App.tsx`, lớp gọi API ở `src/api.ts` và các tính năng ở `src/`. Xem `vite.config.ts` và `server/store-middleware.ts` khi thay đổi proxy hoặc endpoint phía web.
- `apps/api` là API Spring Boot trên Java 17. Mã Java ở `src/main/java/com/quochuy/`, với các package `store`, `security`, `chat`, `notification`, `websocket` và `ai`. Cấu hình Spring và mapper MyBatis ở `src/main/resources/`. Test ở `src/test/`.
- `apps/chatbot` mới có hướng dẫn cho service Python dự kiến. Spring Boot đang xử lý các câu trả lời AI.
- `apps/web-nextjs-backup` lưu bản Next.js trước đây. `infra/` chứa cấu hình Compose và Nginx, còn `deploy/` chứa mẫu biến môi trường.

## Chọn cách xử lý theo yêu cầu

| Yêu cầu | Cách làm và điểm dừng |
| --- | --- |
| Hỏi, phân tích hoặc review | Lần theo mã, nêu bằng chứng và điều chưa xác minh. Nếu chỉ được giao phân tích, trả lời trong chat và giữ nguyên các file. |
| Sửa nhỏ, mục tiêu đã rõ | Dùng prompt hoặc ticket làm căn cứ. Tái hiện lỗi nếu có, sửa đúng phạm vi rồi kiểm tra hành vi bị ảnh hưởng. Không cần tạo spec riêng. |
| Viết hướng dẫn vận hành | Đối chiếu lệnh và điều kiện môi trường. Cập nhật tài liệu tương ứng trong `docs/runbooks/`, ghi rõ bước nào đã thực sự chạy. |
| Viết spec, tách service hoặc đổi luồng dữ liệu còn nhiều quyết định | Đọc ticket và spec hiện có. Đề xuất ranh giới và các lựa chọn cần chốt trước khi viết mã. Khi được giao soạn đặc tả, tạo hoặc cập nhật `specs/<chủ-đề>/requirements.md` với mục tiêu, phạm vi, câu hỏi, tiêu chí nghiệm thu và task. Dừng ở tài liệu nếu chỉ được giao viết spec. |
| Triển khai một task theo spec | Đọc bản đã chốt và hợp đồng liên quan. Chỉ làm task được giao, đối chiếu kết quả với từng tiêu chí. Nếu bản nháp còn quyết định ảnh hưởng đến task, nêu rõ điểm cần chốt trước khi triển khai phần đó. |

Ưu tiên phạm vi được giao. Nếu yêu cầu chỉ sửa Markdown, giữ nguyên mã, cấu hình và dữ liệu. Nếu không đọc được ticket, báo phần còn thiếu và dùng thông tin đã có, tránh tự đặt yêu cầu nghiệp vụ.

## Chọn hướng dẫn theo nơi làm việc

Từ gốc repo, mở hướng dẫn của từng app bị ảnh hưởng trước khi sửa. Khi luồng đi qua nhiều app, đọc cả bên gọi và bên nhận.

- Giao diện, route, proxy, phiên trình duyệt và nhận tin realtime → [web](apps/web/AGENTS.md).
- Endpoint, phân quyền, nghiệp vụ, SQL, sự kiện và xử lý AI hiện tại → [API](apps/api/AGENTS.md).
- Chẩn đoán lỗi giỏ, Stripe hoặc transaction của chat → [vấn đề đã biết](docs/known-issues.md). Khi chạy thử Stripe, xem [runbook](docs/runbooks/stripe-local.md) và [tiêu chí nghiệm thu](specs/stripe-local/requirements.md).
- Tách chatbot → đọc hướng dẫn API và [Python](apps/chatbot/AGENTS.md), [spec chatbot](specs/chatbot-python/requirements.md) và [hợp đồng Spring–Python](docs/contracts/chatbot-v1.md). Phạm vi GENERAL và HTTP đang là đề xuất.

## Chạy local

1. Chuẩn bị PostgreSQL dev có schema Store và dữ liệu thử. Trỏ API vào DB này bằng `SPRING_DATASOURCE_URL`, `SPRING_DATASOURCE_USERNAME` và `SPRING_DATASOURCE_PASSWORD`.
2. Từ gốc repo, lấy mẫu `deploy/infra.example.env` để tạo `deploy/infra.env` và điền thông tin local. Chạy `docker compose --env-file deploy/infra.env -f infra/docker-compose.infra.yml up -d redis rabbitmq`. Cổng mặc định là Redis `6379`, RabbitMQ AMQP `5672` và STOMP `61613`.
3. Từ `apps/api`, đặt biến Redis và RabbitMQ trùng với cấu hình Compose, rồi chạy `.\mvnw.cmd '-Dspring-boot.run.profiles=dev' spring-boot:run`. Bật `WS_RELAY_ENABLED=true` để dùng STOMP relay và `CHAT_RABBIT_EVENTS_ENABLED=true` để dùng AMQP cho sự kiện chat.
4. Từ `apps/web`, chạy `npm.cmd ci` rồi `npm.cmd run dev`. Web mặc định ở `http://localhost:3000` và proxy API đến `http://127.0.0.1:8080`.

Xem tên biến, callback sản phẩm và cách chọn cổng trong [hướng dẫn chạy local](README.md#local-development).

## Build và kiểm thử

| Thư mục | Lệnh PowerShell |
| --- | --- |
| `apps/web` | `npm.cmd run check` và `npm.cmd run build` |
| `apps/api` | `.\mvnw.cmd clean package -DskipTests` và `.\mvnw.cmd test` |

Trên macOS hoặc Linux, dùng `npm` và `./mvnw`. Web chưa có script test trong `package.json`. Khi chạy test Spring, dùng cấu hình dev riêng và khóa Gemini giả vì `StoreApplicationTests` in thuộc tính API key vào log. [Chi tiết build và test](README.md#build-and-test)

### Kiểm tra trước khi bàn giao

Sau khi hoàn tất thay đổi của một task, chạy kiểm tra cho từng app bị ảnh hưởng theo bảng trên. Chỉ khởi động những dịch vụ cần cho ca kiểm tra.

- **Web** — Chạy cả `check` và `build`. Nếu đổi hành vi giao diện, thử thêm luồng tương ứng trên trình duyệt.
- **API** — Chạy test Spring với cấu hình thử riêng. Kiểm tra thêm hành vi thay đổi qua test phù hợp hoặc kịch bản API có thể lặp lại. Khi cần đóng gói, dùng thêm lệnh `package` có `-DskipTests`, lệnh này bỏ qua bước chạy test.
- **Giao tiếp giữa các app** — Kiểm tra request, response và xử lý lỗi ở cả hai phía. Phân biệt ca dùng dịch vụ giả lập với ca tích hợp thực tế.
- **Chỉ sửa Markdown** — Kiểm tra diff, liên kết, đường dẫn và các lệnh được ghi so với cấu hình. Mặc định bỏ qua build và test ứng dụng.

Bàn giao bằng diff hoặc danh sách file đã đổi, lệnh và kết quả thực tế, tiêu chí còn thiếu bằng chứng. Nếu một bước bị chặn, nêu nguyên nhân và tiếp tục các kiểm tra độc lập. Chỉ báo đạt cho ca đã kiểm tra.

## Cách phối hợp

- Dùng PostgreSQL và tài khoản thử của môi trường phát triển khi xác minh luồng có ghi dữ liệu.
- Ghi tên biến cấu hình trong tài liệu và giữ giá trị mật khẩu, API key và bí mật trong môi trường local hoặc tệp được Git bỏ qua.
- Loại bỏ khóa, cookie và nội dung hội thoại riêng tư khi dẫn log hoặc báo cáo. Giữ nguyên thay đổi có sẵn của người dùng ngoài phạm vi công việc.
- Ghi rõ cách tái hiện, kết quả thực tế, kỳ vọng và phần chưa xác minh trong [danh sách vấn đề đã biết](docs/known-issues.md).
