# Lộ trình chatbot Python · Chuyển thẳng sang FULL

[Đặc tả và tiêu chí nghiệm thu](requirements.md#acceptance) · [Luồng xử lý](architecture-evolution.md#full) · [Hợp đồng gRPC](../../docs/contracts/chatbot-v1.md#generate-reply) · [ADR 0001](../../docs/decisions/0001-grpc-chat.md)

**Quyết định** · Ngay từ lần tích hợp đầu tiên, Spring giao trọn lượt AI cho Python bằng `GenerateReply` với `routing_mode=FULL`. Python chọn FAQ, CACHE, BUSINESS, RAG hoặc GENERAL. Bỏ bước tích hợp riêng `GENERAL_ONLY`. Trong thời gian chuyển đổi, mỗi lượt chỉ chạy một router.

| Mốc | Kết quả bàn giao | Điều kiện bắt đầu |
| --- | --- | --- |
| [1 · Python xử lý trọn lượt](#moc-1) | Gọi trực tiếp Python và kiểm chứng đủ năm nguồn | Schema v1, PostgreSQL + pgvector và dữ liệu thử |
| [2 · Spring gọi FULL](#moc-2) | Trang chat và widget gửi, nhận và tải lại đúng tin qua Spring | Phát triển client song song với mốc 1 bằng server giả. Nghiệm thu hai service sau khi Python đạt mốc 1 |
| [3 · Chuyển quyền sở hữu và vận hành](#moc-3) | Python quản lý dữ liệu AI và nhập tài liệu. Có bằng chứng quay lui trước khi gỡ AI Java | Mốc 2 đạt trên môi trường thử và đã kiểm kê dữ liệu cần chuyển |

**Hiện trạng** · [BE-01](be-01.md#results) vẫn gọi Java. [Server Python FULL](../../apps/chatbot/README.md#py-01) chạy độc lập với database riêng, dữ liệu sơn tổng hợp và API Ollama giả lập. Xem [kiểm thử](../../apps/chatbot/tests/test_pg_full.py). Tích hợp Spring và chuyển dữ liệu thật chưa thực hiện.

<a id="moc-1"></a>

## Mốc 1 · Xây dựng dịch vụ AI độc lập bằng Python

**Bàn giao** · Một tiến trình Python chạy độc lập. Client thử luôn gửi `FULL`. Router Python chọn nguồn dựa trên câu hỏi, lịch sử và dữ liệu được phép sử dụng.

[Thiết kế mốc 1](moc-1-python-ai.md) · [Module và trách nhiệm](moc-1-python-ai.md#modules) · [Luồng FULL](moc-1-python-ai.md#luong-full) · [Quyết định đã chốt](moc-1-python-ai.md#quyet-dinh)

- Dùng lại `grpc.aio`, schema v1, kiểm tra dữ liệu, deadline, hủy và shutdown của PY-01. Client và server dùng `FULL` trực tiếp. Giữ nguyên số hiệu các trường và giá trị enum đã phát hành.
- Chuyển phân loại, định tuyến, dựng prompt và gọi model sang Python. Tra FAQ trước cache, sau đó xét BUSINESS, RAG và GENERAL. Dùng provider giả có bộ đếm và adapter Gemini với SDK giả khi kiểm thử. Ghi riêng kết quả nếu có chạy model thật.
- Dùng database `chatbot_db` riêng với schema `chatbot_ai`. Nạp FAQ, cache theo trợ lý, tài liệu và vector mẫu. Kiểm tra chuẩn hóa tiếng Việt, hạn dùng, lọc dữ liệu cá nhân, embedding và tìm kiếm kết hợp vector với full-text.
- Thử BUSINESS với dữ kiện giả theo quyền của từng người dùng. Khi thiếu quyền hoặc dữ kiện, trả hướng dẫn an toàn. Tra cứu đơn hàng thật qua `GetOrderContext` thuộc mốc 2 vì [Java hiện cũng chưa có dữ kiện thật](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java#L31).

**Nghiệm thu** · Chạy [ma trận kiểm thử Python](moc-1-python-ai.md#kiem-thu) và lưu bộ câu hỏi tái sử dụng ở mốc 2, nguồn kỳ vọng và thực tế, số lần gọi provider, usage, độ trễ và lỗi. FAQ/CACHE có 0 lần gọi model. Thử cả câu ngoài phạm vi RAG, thiếu quyền, timeout, hủy, lỗi provider và hai RPC độc lập. Đối chiếu [AC2, AC5 và AC6](requirements.md#acceptance) ở phạm vi Python.

<a id="be-02"></a>
<a id="moc-2"></a>

## Mốc 2 · Tích hợp Spring Boot trực tiếp với Python FULL

**Bàn giao** · Một lượt `USER_AI` đi từ React qua Spring tới Python và trở về đúng hội thoại. Phần việc Java của BE-02 nằm ở đây. Điểm tích hợp là [AiChatService.processNext](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java#L34), ngay sau khi transaction nhận việc đã commit.

1. **Đo Java trước thay đổi.** Chạy [bộ câu hỏi mốc 1](moc-1-python-ai.md#kiem-thu) và kịch bản ba tin bên dưới trên PostgreSQL thử. Ghi cấu hình worker, pool, dữ liệu, tải và provider để có thể chạy lại trong cùng điều kiện.
2. **Nối client.** Dùng [stub sinh từ Maven](../../apps/api/pom.xml#L245), thêm transport phù hợp, dùng lại channel và đóng khi dừng. Chọn loại stub, giới hạn RPC đồng thời, cách xử lý quá tải và deadline theo thời gian lease còn lại. Đối chiếu xác thực service, giới hạn byte/token và dữ liệu được gửi trước khi dùng dữ liệu thật.
3. **Chọn đường xử lý một lần cho mỗi lượt.** Khi chọn Python, bỏ qua toàn bộ router Java. `ChatbotGrpcClient` dự kiến lấy các trường được phép gửi từ [AiReplyWork](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java) và gọi [GenerateReply với FULL](../../docs/contracts/chatbot-v1.md#generate-reply). Giữ đường Java hiện có để đối chiếu và quay lui cho lượt mới. Chat người với người luôn bỏ qua AI.
4. **Xử lý kết quả theo BE-01.** Kiểm tra ID, attempt, nguồn, nội dung và danh sách usage. Giữ transaction ghi tin, kiểm tra lại quyền và lease, phát sự kiện sau commit. Với `FULL`, Python ghi cache và usage chi tiết. Spring lưu liên kết, trạng thái và số đo RPC. Không gọi lại hoặc gọi bù Java khi lỗi.
5. **Nối gRPC ngược.** Python gọi `GetOrderContext` khi cần dữ kiện thật. Spring xác minh lượt và quyền sở hữu, chỉ trả trạng thái được phép. Kiểm tra sai chủ, mất quyền, dữ kiện thiếu, RPC chậm và không còn thời gian. Giữ dữ kiện giả cho kiểm thử độc lập.
6. **Chạy xuyên các tiến trình.** Dùng Python với provider giả, thử cả trang chat, widget, tải lại lịch sử và [địa chỉ STOMP](../../docs/known-issues.md#chat-stomp). Ghi rõ ca chỉ dùng server gRPC giả, ca dùng tiến trình Python và ca đã quan sát trên trình duyệt.

**Nghiệm thu** · Chạy [AC1–AC6](requirements.md#acceptance). Kiểm tra riêng từng nguồn. Mỗi lượt thử thành công gửi đúng một RPC, không gọi router hoặc embedding Java. Kiểm tra thêm các tình huống sau.

| Kịch bản | Bằng chứng cần có |
| --- | --- |
| Giữ RPC của M1 trong hội thoại C1, gửi M2 ở C1 và M3 ở C2 | M2 commit ở `PENDING` trước khi thả M1. M3 hoàn tất khi còn worker rảnh và chưa đạt giới hạn RPC đồng thời. Đo thời điểm commit, khóa, transaction và connection Hikari trong lúc chờ theo [ca BE-01](../../apps/api/src/test/java/com/quochuy/ai/chat/Be01IT.java#L202). |
| Gửi trùng, sai ID/attempt, kết quả rỗng hoặc muộn, hết lease, restart | Mỗi lượt thành công có một tin AI và một sự kiện sau commit. Lượt thất bại không tạo tin AI. Lượt cũ không ghi đè lượt mới. M1 không thấy M2. Worker tìm lại `PENDING`. |
| Python tắt, timeout, hủy, quá tải hoặc đổi về Java | Lỗi RPC được ghi bằng mã đã lọc, không gọi bù. Khi chủ động chuyển về Java, lượt mới vẫn chạy dù Python tắt. Channel được dùng lại và đóng đúng lúc. |
| So sánh với Java | Báo cáo theo từng nguồn về p50/p95 từ khi lưu câu hỏi đến khi lưu tin đáp, thông lượng, tỷ lệ lỗi, thời gian chờ hàng đợi, số lần gọi model và chi phí nếu đo được. |

<a id="moc-3"></a>

## Mốc 3 · Chuyển quyền sở hữu dữ liệu và hoàn thiện vận hành

**Bàn giao** · Python là bên duy nhất quản lý nghiệp vụ và dữ liệu AI. Spring giữ nghiệp vụ Store, quyền truy cập, lưu tin, trạng thái xử lý và realtime.

- Diễn tập chuyển dữ liệu trên bản sao. Đối soát ID, số dòng, checksum, nhóm tài liệu, phiên bản embedding, số chiều và lịch sử usage. Tạm dừng nhập hoặc đồng bộ thay đổi trước khi chuyển quyền ghi. Mỗi tập dữ liệu chỉ có một bên ghi tại một thời điểm.
- Chuyển luồng nhập tài liệu hiện có sang Python. Kiểm tra định dạng, trích xuất, chia đoạn, embedding theo lô và kích hoạt chỉ mục chỉ sau khi hoàn tất. Thử tệp hỏng và khôi phục phiên bản trước.
- Hoàn thiện Docker, cấu hình mạng nội bộ, health check, CI kiểm tra hợp đồng và test. Theo dõi độ trễ, tuổi hàng đợi, lỗi, tải CPU/RAM, quota và chi phí. Chốt ngưỡng chấp nhận từ số đo mốc 2.
- Mở dần theo nhóm hội thoại với `FULL`. Diễn tập mất kết nối và [quay lui](requirements.md#rollback). Đối soát dữ liệu mới, các lượt còn chạy và quyền ghi trước khi mở lại lưu lượng.

**Nghiệm thu** · Đạt [AC9](requirements.md#acceptance), chạy lại AC1–AC6 sau chuyển đổi và lưu báo cáo đối soát, hướng dẫn triển khai, phục hồi, kết quả diễn tập. Chỉ sau đó mới gỡ các thành phần AI Java đã ngừng sử dụng, gồm router, provider, tác vụ nhập, thư viện Spring AI, cấu hình và quyền DB liên quan. Giữ khả năng phục hồi bằng phiên bản đã kiểm chứng.

## Tra cứu mã cũ và phạm vi mở rộng

Các mã sau giúp tra cứu lịch sử giao việc. Nhóm theo dõi tiến độ bằng ba mốc ở trên.

| Mã trong lộ trình cũ | Phạm vi hiện tại |
| --- | --- |
| PY-00, PY-00A, RPC-01, PY-01, BE-01 | Nền tảng đã có, giữ nguyên bằng chứng kiểm thử |
| BASE-01, PY-02, PY-03, LLM-01, LLM-02, RAG-03 | Mốc 1 xây bộ câu hỏi và nghiệp vụ Python. Mốc 2 dùng lại để đối chiếu |
| BASE-02, BE-02, INT-01, INT-02 | Mốc 2 tích hợp thẳng `FULL`. Mốc 3 chuyển quyền ghi và diễn tập vận hành |
| DATA-01, RAG-01, RAG-02, OPS-01, CLEAN-01 | Dữ liệu thử và truy xuất ở mốc 1. Chuyển dữ liệu, nhập tài liệu, vận hành và dọn mã ở mốc 3 |
| BIZ-01 | Mốc 2 bổ sung gRPC Python → Spring để tra cứu đơn đã kiểm tra quyền |
| MQ-01, MQ-02, MQ-03, STREAM-01, WEB-01 | Mở rộng riêng cho RabbitMQ xử lý tài liệu lớn và streaming. [AC7–AC8](requirements.md#acceptance) áp dụng khi triển khai các tính năng tương ứng |

Khi cập nhật tiến độ, liên kết PR hoặc commit, môi trường, lệnh tái hiện, kết quả từng tiêu chí và giới hạn kiểm chứng theo [quy trình bàn giao](../../CONTRIBUTING.md#verification).
