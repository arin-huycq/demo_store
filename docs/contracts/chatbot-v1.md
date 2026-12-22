# Hợp đồng chatbot v1 · Spring Boot, Python và RabbitMQ

[Đặc tả](../../specs/chatbot-python/requirements.md) · [Task triển khai](../../specs/chatbot-python/tasks.md)

**Trạng thái** — [Protobuf unary](../../apps/contracts/proto/chatbot/v1/chatbot.proto) và [server thử PY-01](../../apps/chatbot/README.md#py-01) đã có trong repo. [BE-01](../../specs/chatbot-python/be-01.md) quản lý lượt ở Spring. Chưa tích hợp client gRPC vào luồng chat. Streaming và queue tài liệu là thiết kế cho giai đoạn sau.

## 1. Bản đồ giao tiếp

| Bên gọi → bên nhận | Hợp đồng dự kiến | Khi sử dụng |
| --- | --- | --- |
| React → Spring | `POST /api/backend/messages` và API lịch sử hiện tại | Spring trả tin người dùng đã lưu. Web nhận `message.created` qua STOMP khi có tin mới. |
| Spring → Python | `chatbot.v1.ChatbotService/GenerateReply`, unary gRPC | Một lượt hỏi đáp. Spring chỉ gọi sau khi đã commit tin. |
| Spring → Python | `chatbot.v1.ChatbotService/GenerateReplyStream`, server streaming | Giai đoạn sau, mỗi lượt chọn một trong hai phương thức. |
| Python → Spring | `store.v1.StoreContextService/GetOrderContext`, unary gRPC | Mở rộng BUSINESS khi người hỏi cần dữ liệu đơn hàng đã phân quyền. |
| Spring → RabbitMQ → Python | `ImportDocument` | Yêu cầu nhập một phiên bản tài liệu, xử lý nền. |
| Python → RabbitMQ → Spring | `DocumentImported` hoặc `DocumentImportFailed` | Kết quả cuối để Spring cập nhật trạng thái admin. |

**Phạm vi [BE-02](../../specs/chatbot-python/tasks.md#be-02).** Chỉ gọi `GenerateReply` sau khi Java chọn GENERAL. Java vẫn có thể chạy truy xuất RAG và gọi embedding trước khi đi đến GENERAL. Việc chuyển prompt RAG, vector, từng đoạn tài liệu và embedding sang Python thuộc kiến trúc đích.

## 2. Quy ước gRPC và Protobuf

Hợp đồng chat ở `apps/contracts/proto/chatbot/v1/`. Hợp đồng Store sẽ bổ sung sau. Sinh client và server Java/Python từ cùng phiên bản. Ghi lại phiên bản compiler, plugin và runtime khi triển khai. Giữ nguyên số trường khi phát hành, dành riêng số và tên đã xóa, kiểm thử client cũ với server mới. Thay đổi không tương thích đi qua phiên bản mới. Xem [hướng dẫn Protobuf](https://protobuf.dev/best-practices/dos-donts/).

Mỗi enum dành giá trị 0 cho `UNSPECIFIED`. Từ chối giá trị thiếu khi trường đó bắt buộc. Dùng trường có mặt tùy chọn cho các số đo có thể thiếu. Kiểm tra kích thước, miền giá trị và quyền tại runtime dù client đã có kiểu dữ liệu.

<a id="generate-reply"></a>

### 2.1. GenerateReply

[Schema unary](../../apps/contracts/proto/chatbot/v1/chatbot.proto) quy định kiểu và số trường. [Mapper PY-01](../../apps/chatbot/src/demo_store_chatbot/rpc/mapping.py) kiểm tra dữ liệu đầu vào. Mỗi ID lịch sử phải là UUID khác nhau và khác `request_id`. Hai tin khác ID vẫn có thể trùng nội dung.

**Môi trường thử local.** [Server PY-01](../../apps/chatbot/src/demo_store_chatbot/rpc/server.py) nghe trên `127.0.0.1`, mặc định `50051` khi chạy [main.py](../../apps/chatbot/src/demo_store_chatbot/main.py). Gửi đúng một metadata `x-demo-service` với giá trị `store-api` như [client mẫu](../../apps/chatbot/examples/py01_client.py). Interceptor trả `UNAUTHENTICATED` nếu thiếu và `PERMISSION_DENIED` nếu sai hoặc lặp. Đây là quy ước mô phỏng trên loopback, chỉ dùng với dữ liệu giả. Xác thực giữa các service còn phải chốt cho INT-01.

| Trường yêu cầu | Kiểu Protobuf | Quy tắc |
| --- | --- | --- |
| `request_id` | string UUID | Bằng ID tin người dùng đã lưu. Giữ nguyên khi thử lại cùng lượt. |
| `attempt` | uint32 | Số lần xử lý, bắt đầu từ 1. Spring tăng khi cấp lượt mới. |
| `conversation_id` | string UUID | Spring kiểm tra tin thuộc đúng hội thoại và người gửi còn quyền. |
| `assistant_code` | string | Mã trợ lý của hội thoại, ví dụ `general`. Python phân loại nhóm tài liệu riêng. |
| `question` | string | Nội dung tin đích đã lọc, bắt buộc còn nội dung. |
| `history` | danh sách Message | Xếp từ cũ đến mới. Mỗi phần tử gồm `message_id`, `role` và `content`. Đợt đầu chỉ gửi tối đa 19 tin USER trước tin đích. Không lặp lại `question` hoặc đưa tin mới hơn vào lịch sử. |
| `routing_mode` | enum | `GENERAL_ONLY` cho đợt đầu đã được router Java chọn, `FULL` khi Python sở hữu router. Chỉ Spring đặt theo cấu hình triển khai. |

| Trường kết quả | Kiểu Protobuf | Quy tắc |
| --- | --- | --- |
| `request_id`, `attempt` | như yêu cầu | Phải khớp lượt đang xử lý. Spring loại kết quả trễ hoặc sai ID. |
| `content` | string | Có nội dung sau khi loại khoảng trắng, nằm trong giới hạn đã thống nhất. |
| `source` | enum | `FAQ`, `CACHE`, `BUSINESS`, `RAG` hoặc `GENERAL`. Adapter Java ánh xạ `GENERAL` sang `AiAnswerSource.AI` trong giai đoạn chuyển đổi. |
| `latency_ms` | uint64 | Thời gian xử lý tại Python. Spring đo riêng thời gian toàn RPC và thời gian từ lúc lưu tin. |
| `usage` | danh sách ModelUsage | Mỗi lần gọi thực tế có `operation`, `provider`, `model`, `latency_ms` và các số token nếu provider trả về. FAQ và cache có danh sách rỗng. |

`ModelUsage` phân biệt `GENERATION`, `EMBEDDING` và `VISION`. Các trường `prompt_tokens`, `completion_tokens`, `total_tokens` là số nguyên không âm tùy chọn. Thiếu số liệu không được suy thành 0. Khi lỗi, Python vẫn ghi nhận lần gọi và trạng thái chưa rõ nếu thiếu phản hồi. Spring lưu liên kết request với tin AI. Python là nguồn đối soát chi phí sau khi chuyển giao.

**Ví dụ kiểm thử unary với dữ liệu giả**

| Thành phần | Giá trị |
| --- | --- |
| ID tin hỏi và lần xử lý | `11111111-1111-4111-8111-111111111111`, `1` |
| Hội thoại và trợ lý | `22222222-2222-4222-8222-222222222222`, `general` |
| Dữ liệu vào | `GENERAL_ONLY`, lịch sử rỗng, câu hỏi “Gỗ sồi có đặc điểm gì?” |
| Kết quả giả | Cùng ID và lần xử lý, `GENERAL`, “Gỗ sồi có vân rõ.”, 125 ms |
| Usage giả | Một mục `GENERATION`, provider `test-double`, model `demo-model`, 120 ms, bỏ trống các trường token. |
| Kiểm tra âm | Đổi ID, trả chuỗi rỗng hoặc gửi lại lần 1 khi lần 2 đang chạy. Không tạo tin AI từ kết quả đó. |

### 2.2. Bảo mật, lỗi và thời hạn

- Chỉ mở cổng gRPC trong mạng nội bộ. Xác thực danh tính service ở cả hai chiều. Đề xuất mTLS giữa các máy. Dùng danh tính giả trong test. Không chuyển cookie, JWT trình duyệt hoặc API key nhà cung cấp trong request nghiệp vụ.
- Đặt deadline rõ ràng trên client. Python dành thời gian trả kết quả và truyền ngân sách còn lại cho provider hoặc RPC phụ. Hủy tác vụ hạ nguồn khi có thể. Spring dùng lại channel và giới hạn số lượt đồng thời. Xem [deadline của gRPC](https://grpc.io/docs/guides/deadlines/).
- BE-02 không tự gọi lại hoặc gọi thêm model Java cho cùng lượt khi RPC lỗi. Chuyển cờ sang Java áp dụng cho lượt mới. Một deadline hết hạn chưa cho biết provider đã tính phí hay chưa.

| Tình huống | [Status gRPC](https://grpc.io/docs/guides/status-codes/) | Hành vi |
| --- | --- | --- |
| Thiếu ID, sai cấu trúc, câu rỗng | `INVALID_ARGUMENT` | Sửa dữ liệu đầu vào, không gọi model. |
| Thiếu danh tính hoặc thiếu quyền | `UNAUTHENTICATED` hoặc `PERMISSION_DENIED` | Dừng xử lý và ghi mã lỗi đã lọc. |
| Vượt quota hoặc giới hạn tải | `RESOURCE_EXHAUSTED` | Ghi mã lỗi nội bộ và kết thúc lượt. |
| Mất kết nối hoặc provider tạm ngưng | `UNAVAILABLE` | Ghi nhận lỗi, không tự phát lại yêu cầu. |
| Hết hạn hoặc client hủy | `DEADLINE_EXCEEDED` hoặc `CANCELLED` | Đóng lượt, loại kết quả muộn. |
| Model trả nội dung rỗng hoặc xử lý lỗi | `INTERNAL` | Ghi nguyên nhân nội bộ đã lọc, chỉ trả lỗi an toàn cho bên gọi. |

Lỗi RPC sau khi tin người dùng đã commit không thể thay đổi phản hồi HTTP trước đó. Theo BE-01, Spring chỉ ghi `FAILED` cùng mã lỗi nội bộ nếu lượt còn hiệu lực. Không ghi đè lượt khác. Giữ UI hiện tại, người dùng thử lại bằng tin mới.

**Ba mốc thời gian.** Lease mặc định 120 giây bảo vệ quyền ghi của worker. Deadline RPC do client BE-02 đặt cho từng lời gọi. [Controller PY-01](../../apps/chatbot/src/demo_store_chatbot/rpc/chatbot_controller.py) dành tối đa 10 giây cho xử lý GENERAL và chừa 50 ms cho phản hồi nếu có deadline. Hai giá trị trong Python là thiết lập thử local.

### 2.3. Streaming và dữ liệu nghiệp vụ

- `GenerateReplyStream` dùng cùng yêu cầu. Mỗi phần có `request_id`, `attempt`, `sequence` tăng dần và loại `DELTA` hoặc `FINAL`. DELTA mang đoạn text tạm. FINAL mang kết quả đầy đủ theo mục 2.1. Spring thay phần tạm bằng tin đã commit, không nối lại toàn bộ nội dung vào các đoạn trước. Nếu thiếu FINAL, không ghi tin thành công. Thử cả trường hợp hủy và nhận lại sự kiện sau khi kết nối lại.
- `GetOrderContext` nhận `request_id`, `attempt` và mã đơn tùy chọn. Spring tra ngược người gửi từ lượt hợp lệ, kiểm tra thành viên, quyền sở hữu đơn và danh tính service. Chỉ trả các trường được phép như trạng thái và thời điểm cập nhật. Không tin ID người dùng do LLM cung cấp. Không phân biệt thông báo đơn không tồn tại với đơn ngoài quyền ở giao diện người dùng.
- Giới hạn RPC phụ trong deadline lượt chính. RPC phụ không gọi lại chatbot. Không giữ transaction hoặc dùng chung một nhóm worker đã bị chặn hết bởi các lượt chat đang đợi dữ liệu. Nếu thiếu dữ kiện thì trả hướng dẫn an toàn, bỏ qua cache dùng chung.

## 3. Hợp đồng RabbitMQ cho tài liệu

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
