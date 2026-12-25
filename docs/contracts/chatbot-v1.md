# Hợp đồng chatbot v1 · Spring Boot, Python và RabbitMQ

[Đặc tả](../../specs/chatbot-python/requirements.md) · [Lộ trình ba mốc](../../specs/chatbot-python/tasks.md)

**Hiện có** · [Python FULL](../../apps/chatbot/README.md#py-01) nhận `FULL = 2`. `GENERAL_ONLY = 1` được giữ trong [schema](../../apps/contracts/proto/chatbot/v1/chatbot.proto) để đọc thông điệp cũ. Spring đang gọi router Java theo [BE-01](../../specs/chatbot-python/be-01.md).

**Hợp đồng cần triển khai** · [Mốc 1](../../specs/chatbot-python/tasks.md#moc-1) bổ sung xử lý `FULL` ở Python. [Mốc 2](../../specs/chatbot-python/tasks.md#moc-2) dùng thẳng `FULL` cho mọi yêu cầu từ Spring tới chatbot. Giữ giá trị enum cũ để bảo toàn tương thích Protobuf. Spring giao trọn lượt cho Python ngay từ mốc này.

## 1. Bản đồ giao tiếp

| Bên gọi → bên nhận | Hợp đồng dự kiến | Khi sử dụng |
| --- | --- | --- |
| React → Spring | `POST /api/backend/messages` và API lịch sử hiện tại | Spring trả tin người dùng đã lưu. Web nhận `message.created` qua STOMP khi có tin mới. |
| Spring → Python | `chatbot.v1.ChatbotService/GenerateReply`, unary gRPC | Một lượt `USER_AI` chọn Python. Spring gọi sau khi đã commit transaction nhận việc. |
| Spring → Python | `chatbot.v1.ChatbotService/GenerateReplyStream`, server streaming | Mở rộng riêng cho streaming. |
| Python → Spring | `store.v1.StoreContextService/GetOrderContext`, unary gRPC | Mốc 2, BUSINESS khi người hỏi cần dữ liệu đơn hàng đã phân quyền. |
| Spring → RabbitMQ → Python | `ImportDocument` | Mở rộng riêng cho nhập tài liệu lớn, xử lý nền. |
| Python → RabbitMQ → Spring | `DocumentImported` hoặc `DocumentImportFailed` | Kết quả cuối để Spring cập nhật trạng thái admin. |

**Một lượt, một router.** Khi chọn Python, [AiChatService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java#L34) gọi `GenerateReply(FULL)` đúng một lần và bỏ qua toàn bộ router AI Java. Python chọn FAQ → CACHE → BUSINESS → RAG → GENERAL. FAQ và CACHE vẫn đi qua RPC nhưng không gọi provider. Khi chọn đường Java để đối chiếu hoặc quay lui, Spring không gửi RPC. Tin AI và chat người với người không kích hoạt xử lý.

## 2. Quy ước gRPC và Protobuf

Hợp đồng chat ở `apps/contracts/proto/chatbot/v1/`. Hợp đồng Store sẽ bổ sung sau. Sinh client và server Java/Python từ cùng phiên bản. Ghi lại phiên bản compiler, plugin và runtime khi triển khai. Giữ nguyên số trường khi phát hành, dành riêng số và tên đã xóa, kiểm thử client cũ với server mới. Thay đổi không tương thích đi qua phiên bản mới. Xem [hướng dẫn Protobuf](https://protobuf.dev/best-practices/dos-donts/).

Mỗi enum dành giá trị 0 cho `UNSPECIFIED`. Từ chối giá trị thiếu khi trường đó bắt buộc. Dùng trường có mặt tùy chọn cho các số đo có thể thiếu. Kiểm tra kích thước, miền giá trị và quyền tại runtime dù client đã có kiểu dữ liệu.

<a id="generate-reply"></a>

### 2.1. GenerateReply

[Schema unary](../../apps/contracts/proto/chatbot/v1/chatbot.proto) quy định kiểu và số trường. [Mapper FULL](../../apps/chatbot/src/demo_store_chatbot/rpc/mapping.py) kiểm tra dữ liệu đầu vào. Mỗi ID lịch sử phải là UUID khác nhau và khác `request_id`. Hai tin khác ID vẫn có thể trùng nội dung.

**Môi trường thử local.** [Server FULL](../../apps/chatbot/src/demo_store_chatbot/rpc/server.py) nghe trên `127.0.0.1`, mặc định `50051` khi chạy [main.py](../../apps/chatbot/src/demo_store_chatbot/main.py). Gửi đúng một metadata `x-demo-service` với giá trị `store-api` như [client mẫu FULL](../../apps/chatbot/examples/py01_client.py#L18). Interceptor trả `UNAUTHENTICATED` nếu thiếu và `PERMISSION_DENIED` nếu sai hoặc lặp. Đây là quy ước mô phỏng trên loopback, chỉ dùng với dữ liệu giả. Cần chốt xác thực giữa các service và giới hạn dữ liệu ở mốc 2.

| Trường yêu cầu | Kiểu Protobuf | Quy tắc |
| --- | --- | --- |
| `request_id` | string UUID | Dùng `claim.userMessageId` của tin USER đã lưu, khớp với ID tin đích. Không dùng `clientMessageId` và không sinh ID mới. |
| `attempt` | uint32 | Lấy `claim.attempt` do Spring cấp khi nhận việc, bắt đầu từ 1. |
| `conversation_id` | string UUID | Spring kiểm tra tin thuộc đúng hội thoại và người gửi còn quyền. |
| `assistant_code` | string | Mã trợ lý của hội thoại, ví dụ `general`. Python phân loại nhóm tài liệu riêng. |
| `question` | string | Nội dung tin đích đã lọc, bắt buộc còn nội dung. |
| `history` | danh sách Message | Xếp từ cũ đến mới. Mỗi phần tử gồm `message_id`, `role` và `content`. Từ `AiReplyWork.messages` đã lọc, gửi tối đa 19 tin USER trước tin đích. Không lặp lại `question` hoặc đưa tin mới hơn vào lịch sử. |
| `routing_mode` | enum | Spring đặt `FULL` cho mọi RPC chat tích hợp. Chế độ Java không phát sinh RPC. Từ chối giá trị thiếu hoặc không được hỗ trợ. |

| Trường kết quả | Kiểu Protobuf | Quy tắc |
| --- | --- | --- |
| `request_id`, `attempt` | như yêu cầu | Phải khớp lượt đang xử lý. Spring loại kết quả trễ hoặc sai ID. |
| `content` | string | Có nội dung sau khi loại khoảng trắng, nằm trong giới hạn đã thống nhất. |
| `source` | enum | Python trả một trong `FAQ`, `CACHE`, `BUSINESS`, `RAG`, `GENERAL`. Từ chối nguồn thiếu hoặc không nhận diện. Nếu còn dùng [AiAnswerSource](../../apps/api/src/main/java/com/quochuy/ai/chat/enums/AiAnswerSource.java), giữ bốn tên đầu, ánh xạ `GENERAL` sang `AI`. |
| `latency_ms` | uint64 | Thời gian xử lý tại Python. Spring đo riêng thời gian toàn RPC và thời gian từ lúc lưu tin. |
| `usage` | danh sách ModelUsage | Mỗi lần gọi thực tế có `operation`, `provider`, `model`, `latency_ms` và các số token nếu provider trả về. FAQ và cache có danh sách rỗng. |

`ModelUsage` phân biệt `GENERATION`, `EMBEDDING` và `VISION`. Các trường `prompt_tokens`, `completion_tokens`, `total_tokens` là số nguyên không âm tùy chọn. Thiếu số liệu không được suy thành 0. Khi lỗi, Python vẫn ghi nhận lần gọi và trạng thái chưa rõ nếu thiếu phản hồi. Spring lưu liên kết request với tin AI. Python là nguồn đối soát chi phí sau khi chuyển giao.

[AiRoutedResponse](../../apps/api/src/main/java/com/quochuy/ai/chat/dto/AiRoutedResponse.java) và [luồng ghi hiện tại](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java) chỉ biểu diễn một bộ số liệu cho mỗi câu trả lời. Ở mốc 2, kiểm tra toàn bộ danh sách trước khi chuyển về DTO nội bộ. Giữ các mục theo từng lần gọi. Khi danh sách rỗng, bỏ qua việc ghi usage model. Chỉ Python ghi cache của lượt `FULL`. Spring đối chiếu kết quả bằng ID và attempt, ghi trạng thái lượt và đo độ trễ RPC riêng.

**Ví dụ nghiệm thu FULL với dữ liệu giả ở mốc 1 và 2**

| Thành phần | Giá trị |
| --- | --- |
| ID tin hỏi và lần xử lý | `11111111-1111-4111-8111-111111111111`, `1` |
| Hội thoại và trợ lý | `22222222-2222-4222-8222-222222222222`, `general` |
| Dữ liệu vào | `FULL`, lịch sử rỗng, câu hỏi “Gỗ sồi có đặc điểm gì?” |
| Khi không có FAQ, cache, dữ kiện hay tài liệu phù hợp | Cùng ID và lần xử lý, `GENERAL`, “Gỗ sồi có vân rõ.”, 125 ms |
| Usage giả | Trong ví dụ này, giả lập bước truy xuất không gọi embedding. Chỉ có một mục `GENERATION` của `test-double` / `demo-model`, 120 ms, bỏ trống các trường token. |
| Thay dữ liệu thử, giữ `FULL` | Cho câu hỏi khớp FAQ hoặc cache và kiểm tra `usage=[]`. Nếu đã tạo embedding rồi sinh câu, kiểm tra cả `EMBEDDING` và `GENERATION`, kể cả khi [truy xuất xong phải chuyển GENERAL](../../specs/chatbot-python/moc-1-python-ai.md#rag). |
| Kiểm tra âm | Đổi ID hoặc attempt, trả nguồn lạ, nội dung rỗng hay usage sai. Spring loại phản hồi, không lưu tin AI và không làm hỏng lượt mới. |

### 2.2. Bảo mật, lỗi và thời hạn

- Chỉ mở cổng gRPC trong mạng nội bộ. Xác thực danh tính service ở cả hai chiều. Đề xuất mTLS giữa các máy. Dùng danh tính giả trong test. Không chuyển cookie, JWT trình duyệt hoặc API key nhà cung cấp trong request nghiệp vụ.
- Đặt deadline rõ ràng trên client. Python dành thời gian trả kết quả và truyền ngân sách còn lại cho provider hoặc RPC phụ. Hủy tác vụ hạ nguồn khi có thể. Spring dùng lại channel và giới hạn số lượt đồng thời. Xem [deadline của gRPC](https://grpc.io/docs/guides/deadlines/).
- Không tự gọi lại hoặc gọi thêm model Java cho cùng lượt khi RPC lỗi. Chuyển cờ sang Java áp dụng cho lượt mới. Một deadline hết hạn chưa cho biết provider đã tính phí hay chưa.

| Tình huống | [Status gRPC](https://grpc.io/docs/guides/status-codes/) | Hành vi |
| --- | --- | --- |
| Thiếu ID, sai cấu trúc, câu rỗng | `INVALID_ARGUMENT` | Sửa dữ liệu đầu vào, không gọi model. |
| Thiếu danh tính hoặc thiếu quyền | `UNAUTHENTICATED` hoặc `PERMISSION_DENIED` | Dừng xử lý và ghi mã lỗi đã lọc. |
| Vượt quota hoặc giới hạn tải | `RESOURCE_EXHAUSTED` | Ghi mã lỗi nội bộ và kết thúc lượt. |
| Mất kết nối hoặc provider tạm ngưng | `UNAVAILABLE` | Ghi nhận lỗi, không tự phát lại yêu cầu. |
| Hết hạn hoặc client hủy | `DEADLINE_EXCEEDED` hoặc `CANCELLED` | Đóng lượt, loại kết quả muộn. |
| Model trả nội dung rỗng hoặc xử lý lỗi | `INTERNAL` | Ghi nguyên nhân nội bộ đã lọc, chỉ trả lỗi an toàn cho bên gọi. |

Lỗi RPC sau khi tin người dùng đã commit không thể thay đổi phản hồi HTTP trước đó. Theo BE-01, Spring chỉ ghi `FAILED` cùng mã lỗi nội bộ nếu lượt còn hiệu lực. Không ghi đè lượt khác. Giữ UI hiện tại, người dùng thử lại bằng tin mới.

**Ba mốc thời gian.** Lease mặc định 120 giây bảo vệ quyền ghi của worker. Client đặt deadline từng RPC theo thời gian lease còn lại, chừa thời gian cho transaction ghi. Nếu không đủ thời gian thì không gửi. Giới hạn đồng thời và thời gian chờ cần được đo ở mốc 2. [Controller FULL](../../apps/chatbot/src/demo_store_chatbot/rpc/chatbot_controller.py) mặc định dành tối đa 18 giây cho cả lượt và chừa 200 ms cho phản hồi nếu có deadline. Hai giá trị trong Python là thiết lập thử local.

### 2.3. Streaming mở rộng và tra cứu đơn hàng ở mốc 2

Hai RPC dưới đây chưa có trong schema v1 hiện tại. Mốc 1 thử BUSINESS bằng dữ kiện giả. Mốc 2 nối `GetOrderContext` khi tích hợp Spring. [Kịch bản BUSINESS của mốc 1](../../specs/chatbot-python/moc-1-python-ai.md#business) gắn quyền giả với từng lượt trong môi trường thử. Các UUID của request không chứng minh quyền sở hữu đơn hàng.

- `GenerateReplyStream` dùng cùng yêu cầu. Mỗi phần có `request_id`, `attempt`, `sequence` tăng dần và loại `DELTA` hoặc `FINAL`. DELTA mang đoạn text tạm. FINAL mang kết quả đầy đủ theo mục 2.1. Spring thay phần tạm bằng tin đã commit, không nối lại toàn bộ nội dung vào các đoạn trước. Nếu thiếu FINAL, không ghi tin thành công. Thử cả trường hợp hủy và nhận lại sự kiện sau khi kết nối lại.
- `GetOrderContext` nhận `request_id`, `attempt` và mã đơn tùy chọn. Spring tra ngược người gửi từ lượt hợp lệ, kiểm tra thành viên, quyền sở hữu đơn và danh tính service. Chỉ trả các trường được phép như trạng thái và thời điểm cập nhật. Không tin ID người dùng do LLM cung cấp. Không phân biệt thông báo đơn không tồn tại với đơn ngoài quyền ở giao diện người dùng.
- Giới hạn RPC phụ trong deadline lượt chính. RPC phụ không gọi lại chatbot. Không giữ transaction hoặc dùng chung một nhóm worker đã bị chặn hết bởi các lượt chat đang đợi dữ liệu. Nếu thiếu dữ kiện thì trả hướng dẫn an toàn, bỏ qua cache dùng chung.

<a id="document-jobs"></a>

## 3. Mở rộng riêng · RabbitMQ cho tài liệu lớn

Đây là thiết kế cho job nền và [AC7](../../specs/chatbot-python/requirements.md#acceptance). Việc chuyển luồng nhập hiện có sang Python ở [mốc 3](../../specs/chatbot-python/tasks.md#moc-3) có thể hoàn tất độc lập với hàng đợi này.

### 3.1. Chuyển API admin sang xử lý nền

[RagAdminController](../../apps/api/src/main/java/com/quochuy/ai/rag/controller/RagAdminController.java) đang trả HTTP 200 kèm `documentId` sau khi nhập thành công. [React](../../apps/web/src/admin.tsx#L181) đọc trực tiếp trường này. Đề xuất duy trì API cũ trong giai đoạn đối chiếu rồi chuyển UI sang hai API mới.

| API Spring đề xuất | Kết quả |
| --- | --- |
| `POST /api/backend/admin/rag/import-jobs` | Multipart gồm `file` và `assistantCode`. Khi job và outbox đã commit, trả HTTP 202 với `jobId` và `status=PENDING`. |
| `GET /api/backend/admin/rag/import-jobs/{jobId}` | Kiểm tra quyền admin. Trả `jobId`, `status`, `updatedAt`, `documentId` khi hoàn tất hoặc `errorCode` an toàn khi lỗi. |

Các trạng thái hiển thị là `PENDING`, `PROCESSING`, `COMPLETED` và `FAILED`. UI lưu hoặc tìm lại mã job sau khi tải lại trang, dừng polling ở trạng thái cuối và chỉ báo “Đã nhập” khi có `COMPLETED` cùng `documentId`. Không gửi cùng một tệp qua cả API đồng bộ và API nền trong một thao tác.

### 3.2. Định tuyến đề xuất

Dùng exchange `ai.documents.v1` và queue riêng, tách khỏi [queue realtime của chat](../../apps/api/src/main/java/com/quochuy/chat/message/rabbit/RabbitEventConfig.java). Envelope phiên bản 1 gồm `message_id`, `job_id`, `schema_version`, `occurred_at` UTC và payload. ID thông điệp không đổi khi phát lại cùng bản ghi outbox. Các sự kiện khác nhau của cùng job có ID riêng.

| Routing key | Bên phát → queue tiêu thụ | Payload tối thiểu |
| --- | --- | --- |
| `document.import.requested` | Spring → `ai.document.import.v1` | `object_key`, `sha256`, `mime_type`, `size_bytes`, `document_group` và ID người thao tác đã xác thực. |
| `document.import.started` | Python → `store.document.status.v1` | `job_id` trong envelope, thời điểm bắt đầu xử lý. |
| `document.import.completed` | Python → `store.document.status.v1` | `document_id`, `index_version`, `chunk_count`. |
| `document.import.failed` | Python → `store.document.status.v1` | `error_code`, số lần xử lý và lý do đã lọc. |

`object_key` trỏ vào vùng lưu trữ được cấp quyền. Worker kiểm tra phạm vi, dung lượng, loại tệp và checksum trước khi đọc. Không chuyển nguyên file qua broker. Tách quyền publish và consume. Dọn tệp mồ côi nếu lưu tệp thành công nhưng transaction tạo job thất bại.

### 3.3. Giao lại và phục hồi

1. Từng bên ghi thay đổi trạng thái và outbox trong cùng transaction cục bộ. Chỉ đánh dấu đã phát sau khi broker xác nhận và thông điệp được định tuyến thành công. Theo dõi thông điệp bị trả lại.
2. Consumer ghi nhận ID đã xử lý. Worker nhận quyền theo `job_id`, ghi tiến độ bền vững và ngăn hai worker cùng kích hoạt một phiên bản. Khi job dài, đối chiếu giới hạn thời gian ACK với thời gian xử lý hoặc nhận việc vào DB trước, kèm cơ chế phục hồi lượt hết hạn.
3. Chỉ ACK sau khi đã lưu bền vững trách nhiệm xử lý hoặc kết quả. Nếu chết sau commit nhưng trước ACK, lần giao lại kiểm tra trạng thái đã có. Spring bỏ qua sự kiện trùng và không để STARTED đến muộn ghi đè COMPLETED hay FAILED.
4. Lỗi tạm thời được thử lại có khoảng chờ và giới hạn. Tệp hỏng, sai checksum hoặc hết lượt thử chuyển sang trạng thái lỗi, phát kết quả và đưa thông điệp cần điều tra vào hàng đợi lỗi. Theo dõi job quá hạn kể cả khi broker hoặc worker ngừng hoạt động. Kiểm tra trạng thái và quyền trước khi phát lại.
5. Thử ngắt broker sau commit, dừng worker giữa batch và giao lại cùng kết quả hai lần. Đối chiếu số chunks, phiên bản đang phục vụ và thông báo cuối. Xem [RabbitMQ về publisher confirms và consumer acknowledgements](https://www.rabbitmq.com/docs/confirms) và [Transactional Outbox](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html).
