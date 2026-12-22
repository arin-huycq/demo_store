# Chatbot Python · Yêu cầu và kiến trúc đích

**Kiến trúc đích đã thống nhất ngày 18/12/2026.** Spring Boot giữ nghiệp vụ cửa hàng và nhắn tin. Python sẽ tiếp quản toàn bộ nghiệp vụ AI theo từng giai đoạn. Chat dùng gRPC. RabbitMQ sẽ chuyển việc nhập tài liệu RAG cho worker Python và đưa sự kiện kết quả về Spring.

**Hiện trạng ở BE-01** · Trên `react-spring-python` đã có Protobuf và server giả PY-01. [BE-01](be-01.md) đã tách transaction phía Java và đạt 19/19 ca kiểm thử. Spring vẫn dùng router Java. [BE-02](tasks.md#be-02) chỉ thêm lựa chọn Python cho GENERAL. Xem [sơ đồ theo từng mốc](architecture-evolution.md).

[Danh sách task và thứ tự thực hiện](tasks.md) · [Hợp đồng gRPC và RabbitMQ](../../docs/contracts/chatbot-v1.md) · [Quyết định kiến trúc](../../docs/decisions/0001-grpc-chat.md)

## 1. Kết quả cần đạt

- Người dùng gửi tin trên trang chat hoặc widget như hiện tại. Mỗi tin hợp lệ có tối đa một câu trả lời AI được lưu, kể cả khi worker gặp lỗi hoặc nhận kết quả trùng. Chat giữa người với người hoạt động độc lập với Python.
- Người quản trị có thể gửi tài liệu lớn, rời trang rồi quay lại xem tiến độ. Chỉ tài liệu đã xử lý thành công mới xuất hiện trong kết quả tìm kiếm.
- Python tự chọn nguồn trả lời, xây dựng prompt, truy xuất tài liệu và gọi model. Spring kiểm soát người dùng, dữ liệu được phép gửi và nơi lưu câu trả lời.
- Người triển khai có thể phát triển, kiểm thử và triển khai Python độc lập với Spring bằng hợp đồng có phiên bản. Có thể kiểm thử toàn bộ luồng chính với model giả, không cần API key thật.

## 2. Kiến trúc đích

```mermaid
flowchart LR
    Web["React · chat và admin"] -->|REST| Spring["Spring Boot"]
    Spring -->|WebSocket| Web
    Spring --> Store[("Store DB")]
    Spring -->|gRPC GenerateReply| Api["Python grpc.aio"]
    Api -.->|gRPC GetOrderContext khi cần| Spring
    Spring -->|Lưu tệp| Files[("Kho tệp dùng chung")]
    Spring -->|Lệnh nhập tài liệu| Broker["RabbitMQ"]
    Broker -->|Giao việc| Worker["Python worker"]
    Worker -->|Đọc tệp| Files
    Worker -->|Sự kiện hoàn tất hoặc lỗi| Broker
    Broker -->|Cập nhật trạng thái| Spring
    Api --> AI["Nghiệp vụ AI dùng chung"]
    Worker --> AI
    AI --> Data[("AI DB · PostgreSQL + pgvector")]
    AI --> Provider["Gemini hoặc model thử nghiệm"]
```

**Vì sao dùng cả hai kênh?** Một lượt chat cần kết quả từ Python trong thời hạn của RPC. Spring gọi gRPC từ tác vụ nền sau khi đã lưu tin. Với tài liệu 500 trang, người quản trị chỉ cần mã công việc ngay khi hệ thống nhận việc. RabbitMQ làm trung gian cho luồng này. Lệnh `ImportDocument` yêu cầu một worker thực hiện hành động. Sự kiện `DocumentImported` hoặc `DocumentImportFailed` thông báo điều đã xảy ra để Spring cập nhật trạng thái. Việc dùng broker tự nó chưa xác định thông điệp là lệnh hay sự kiện.

### Quyền sở hữu

| Thành phần | Dữ liệu và trách nhiệm |
| --- | --- |
| React | Tiếp tục gửi và đọc tin qua Spring, nhận realtime qua SockJS/STOMP. Bổ sung theo dõi job nhập tài liệu. |
| Spring Boot | Phiên, quyền, sản phẩm, đơn hàng, thành viên hội thoại, `messages`, thứ tự xử lý, liên kết tin hỏi và tin đáp, trạng thái hiển thị cho admin và thông báo. |
| Python gRPC | Phân loại, FAQ, cache, dữ liệu nghiệp vụ đã lọc, RAG, prompt, gọi model, chi phí từng lần gọi. Dùng `grpc.aio`, tách xử lý RPC khỏi logic AI. |
| Python worker | Đọc tệp, trích xuất văn bản hoặc ảnh, chia đoạn, embedding theo lô, lập chỉ mục và công bố phiên bản tài liệu. Dùng chung mã AI với gRPC server, chạy process riêng. |
| PostgreSQL | Đề xuất dùng chung instance ban đầu, tách DB hoặc schema và tài khoản theo service. Python sở hữu FAQ, cache, tài liệu, chunks, chỉ mục, tiến độ xử lý và usage chi tiết. Spring lưu kết quả giao tiếp theo request và bản chiếu trạng thái job. |

Spring không đọc bảng AI trực tiếp sau chuyển đổi. Python không có tài khoản truy cập bảng cửa hàng. Các chiều giao tiếp dùng ID ổn định. Mỗi service chỉ ghi dữ liệu thuộc quyền mình. Đường dẫn file local trong container Spring không được coi là đường dẫn mà worker có thể đọc.

## 3. Các điểm xuất phát cần đo

| Mã nguồn hiện tại | Tác động đến thiết kế |
| --- | --- |
| [AiChatService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java) và [AiReplyTransactions](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java) | Trước BE-01, listener sau commit gọi worker giữ khóa qua router. Trong ca router giả chậm, M2 đã commit khi M1 còn chờ và Hikari báo 0 connection bận lúc kiểm tra. Cần kiểm tra lại với RPC ở BE-02. |
| [MessageService](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java) và [MessageMapper](../../apps/api/src/main/resources/mapper/MessageMapper.xml) | Tin USER mới trong `USER_AI` và yêu cầu AI cùng transaction. Lịch sử lấy tối đa 20 tin USER kết thúc tại tin đích. |
| [Router](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java#L63) và [Business resolver](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java#L31) | Nhánh BUSINESS hiện trả danh sách dữ kiện rỗng. Tra cứu đơn hàng thật là tính năng mở rộng. Cần fixture có dữ kiện để kiểm thử nhánh này. |
| [HybridRagRetriever](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java#L97) và [SQL tìm kiếm](../../apps/api/src/main/resources/mapper/RagChunkMapper.xml#L15) | Đoạn đứng đầu theo vector nhận 0,70 điểm thứ hạng, vượt ngưỡng 0,45 dù độ tương đồng thấp. Đo tỷ lệ GENERAL và kiểm tra cả câu hỏi không liên quan. |
| [RagImportService](../../apps/api/src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java#L50) và [admin React](../../apps/web/src/admin.tsx#L181) | Java đã nhập tài liệu, tạo embedding từng đoạn rồi trả `documentId`. Chuyển sang job nền làm thay đổi thời điểm UI được phép báo thành công. |

Các nhận định trên đến từ mã nguồn. Chưa có số đo tải, thời gian giữ khóa hay chất lượng model thực tế.

## 4. Luồng chat

Sơ đồ mô tả đích tích hợp. Tại BE-01, Spring tự gọi router Java sau khi nhận việc. Trong BE-02, chỉ nhánh GENERAL bật Python mới đi qua RPC. Python chọn nguồn ở chế độ `FULL` sau này.

```mermaid
sequenceDiagram
    participant U as React
    participant S as Spring
    participant D as Store DB
    participant P as Python
    participant M as Provider
    U->>S: POST /api/backend/messages
    S->>D: Lưu tin và yêu cầu AI trong một transaction
    D-->>S: Commit
    S-->>U: Trả tin người dùng đã lưu
    S->>D: Worker nhận lượt và đọc ngữ cảnh, commit
    S->>P: GenerateReply với deadline
    opt Cần gọi model
        P->>M: Embedding hoặc sinh câu trả lời
        M-->>P: Kết quả và usage nếu có
    end
    P-->>S: Kết quả gắn với đúng request và lần xử lý
    S->>D: Kiểm tra lại, lưu một tin AI và hoàn tất lượt
    D-->>S: Commit
    S-->>U: message.created qua WebSocket
    U->>S: Tải lại lịch sử
```

### Quy tắc bắt buộc

1. Chỉ tạo công việc khi đã kiểm tra thành viên, hội thoại là `USER_AI` và vừa thêm thành công một tin người dùng mới. Chống trùng tại DB theo ID tin người dùng. Tin AI không kích hoạt AI lần nữa.
2. Lưu yêu cầu bền vững cùng transaction ghi tin. Ở BE-01, worker quét PostgreSQL theo lịch. Sau khi khởi động lại, Spring tìm được lượt còn chờ ngay cả khi mất sự kiện trong bộ nhớ.
3. Tách transaction nhận việc và transaction ghi kết quả. Giải phóng connection, khóa và transaction trước khi gọi Python, embedding hoặc LLM. Python áp dụng cùng nguyên tắc khi truy cập AI DB và gọi provider.
4. Khi kết quả về, kiểm tra ID, lần xử lý còn hiệu lực, hội thoại, quyền và trạng thái. Chỉ worker giành được quyền hoàn tất mới lưu tin, cập nhật hội thoại và phát sự kiện. Nếu ghi thất bại, rollback cả tin lẫn trạng thái hoàn tất. React hợp nhất theo `messageId` khi sự kiện được giao lại.
5. Khi chuyển sang `FULL`, Python chọn `FAQ → CACHE → BUSINESS → RAG → GENERAL`. Trước đó Spring giữ thứ tự này. FAQ và cache trúng thì dừng trước embedding và LLM. Câu hỏi cần dữ liệu cá nhân mà thiếu quyền hoặc dữ liệu phải trả hướng dẫn an toàn. Không suy đoán đơn hàng. Chỉ dùng cache chung cho câu trả lời công khai, độc lập với phiên và lịch sử.
6. Câu trả lời lưu một lần và chi phí gọi provider là hai vấn đề riêng. Khi mất kết nối sau khi gửi yêu cầu, model vẫn có thể đã tính phí. Ghi nhận lần gọi có kết quả chưa rõ, tránh tự động gọi thêm model Java.

<a id="be-01-policy"></a>

### Chính sách BE-01 và hướng mở rộng

- Xử lý lần lượt theo thứ tự tin người dùng trong từng hội thoại. Hai hội thoại có thể chạy song song. Tin M2 vẫn lưu được khi M1 đang chờ model. Giữ thứ tự bằng số thứ tự cấp trong transaction ngắn, kèm thời hạn giữ việc và số lần xử lý để loại kết quả cũ.
- Trạng thái `PENDING → PROCESSING → COMPLETED` hoặc `FAILED`. Worker tìm lại `PENDING` sau restart. Lease mặc định 120 giây. Lượt quá hạn, lỗi hoặc trả rỗng kết thúc bằng `FAILED` và mã lỗi nội bộ, không tạo tin AI. Bỏ kết quả muộn và cho phép lượt sau chạy. Không tự gọi lại. UI giữ nguyên, thử lại bằng một tin mới.
- Ban đầu giữ hành vi lịch sử USER hiện tại, tối đa 20 tin tính cả câu đang hỏi. Gửi câu hiện tại riêng đúng một lần. Thử thêm lịch sử hai chiều sau khi có bộ đánh giá và chính sách lọc dữ liệu.
- Streaming là bước sau unary. Chỉ chuyển các phần tạm qua WebSocket khi UI hỗ trợ. Lưu một tin hoàn chỉnh khi nhận kết quả cuối. Nếu hủy hoặc mất kết nối giữa chừng, không lưu phần dở dang như một câu trả lời thành công.

## 5. Luồng nhập tài liệu và tìm kiếm RAG

1. Spring xác thực admin, kiểm tra định dạng, giới hạn tệp và nhóm tài liệu. Lưu tệp vào kho dùng chung với định danh bất biến và checksum. Ghi job cùng bản ghi outbox trong transaction ngắn. Trả mã theo dõi sau commit.
2. Tiến trình phát outbox chuyển lệnh vào RabbitMQ. Worker Python nhận theo `job_id`, kiểm tra tệp, trích xuất nội dung, chia đoạn, tạo embedding theo lô có giới hạn. Giữ việc nặng CPU ngoài event loop phục vụ chat.
3. Ghi các đoạn vào phiên bản đang chuẩn bị. Khi đủ đoạn và đúng số chiều, kích hoạt phiên bản mới và ghi sự kiện kết quả trong cùng transaction AI DB. Nếu thất bại, bản đang hoạt động vẫn phục vụ tìm kiếm.
4. Spring nhận sự kiện, cập nhật trạng thái theo `job_id` và thông báo cho admin. UI đọc lại được trạng thái sau khi tải lại trang. Chi tiết xác nhận, retry và hàng đợi lỗi nằm trong [hợp đồng](../../docs/contracts/chatbot-v1.md).
5. Tìm kiếm dùng cả pgvector và full-text search, lọc tài liệu đang hoạt động theo nhóm cho phép. Phân biệt mã trợ lý chat `general` với nhóm tài liệu `POLICY`, `USER_GUIDE`, `FAQ`, `COMMON`. Lưu phiên bản model, số chiều và cấu hình chia đoạn. Khi đổi không gian vector, tạo lại chỉ mục riêng và đánh giá trước khi chuyển.

## 6. Chuyển dữ liệu, vận hành và quay lui

- Đối chiếu schema thật với [các mapper](../../apps/api/src/main/resources/mapper/) trước khi lập migration. Kiểm kê `faq_entry`, `ai_answer_cache`, `rag_document`, `rag_chunk`, `rag_import_job`, file gốc và `ai_message_usage`. Giữ liên kết ID và lịch sử usage. Không cộng trùng số liệu giữa hai service.
- Sao chép sang vùng AI thử nghiệm, đối chiếu số bản ghi, checksum tệp, nhóm tài liệu, kích thước vector và kết quả truy vấn mẫu. Có thể tạo lại cache sau khi kiểm tra chính sách riêng tư. Chỉ một bên ghi mỗi tập dữ liệu tại từng mốc chuyển giao.
- Mở dần theo cờ cấu hình, từ model giả đến một nhóm hội thoại thử. Ghim phiên bản xử lý cho từng request. Khi quay lui, ngừng giao việc mới, xử lý nốt hoặc vô hiệu hóa lượt đang chạy, đối soát dữ liệu phát sinh rồi chuyển định tuyến. Giữ Java đến khi diễn tập quay lui thành công.
- Theo dõi p50/p95 từ lúc lưu câu hỏi đến lúc lưu câu trả lời, thời gian chờ connection và khóa, số RPC lỗi, nguồn trả lời, token theo model, độ sâu và tuổi job, số lần giao lại và hàng đợi lỗi. Gắn `request_id` hoặc `job_id` vào log đã lọc. Loại bỏ prompt, văn bản tài liệu, token xác thực và bí mật.
- Đo riêng chi phí máy chủ, dung lượng file và vector, số token sinh và embedding, cả lần retry. Ưu tiên Compose riêng cho API Python và worker, dùng mạng nội bộ. Các mẫu triển khai hiện tại chưa chứng minh nhánh React này đã chạy được trên production.

## 7. Tiêu chí nghiệm thu

| Mã | Ca kiểm tra | Kết quả cần có |
| --- | --- | --- |
| AC1 | Gửi GENERAL với model giả trên widget và trang chat, tải lại trang | Cùng ID xuyên hai service, một tin AI trong DB và UI, không phản hồi lặp. |
| AC2 | Thử FAQ, cache, BUSINESS giả lập, RAG, GENERAL và chat người với người | Trong đợt thử GENERAL, nhánh khác không gọi Python. Sau chuyển toàn bộ, Python chọn đúng nguồn. Chat người với người luôn bỏ qua AI. |
| AC3 | Giữ RPC bằng server giả, gửi M2 cùng hội thoại và ghi vào hội thoại khác | M2 commit được trước khi thả RPC. Quan sát PostgreSQL và pool xác nhận tác vụ chờ RPC không giữ transaction, khóa hoặc connection. |
| AC4 | Giao trùng, timeout, kết quả cũ đến muộn, restart sau khi lưu M1 | Mỗi lượt có tối đa một tin AI. Không mất lượt chờ. M1 không dùng nội dung M2. Hệ thống xử lý tiếp sau lỗi. |
| AC5 | Hai tài khoản hỏi cùng câu về đơn hàng, thử truy cập trái quyền và gọi RPC thiếu xác thực | Từ chối đúng chỗ, không lộ dữ kiện qua cache, log hay câu trả lời. |
| AC6 | Tài liệu đúng nhóm, sai nhóm, đã xóa, thiếu liên quan và vector sai chiều | Chọn đúng nguồn, loại tài liệu không hợp lệ, không ép câu ngoài phạm vi vào RAG. Có bộ câu hỏi và kết quả so với Java. |
| AC7 | Upload tài liệu nhiều trang, restart worker giữa chừng, giao trùng và thử tệp hỏng | UI phân biệt đang xử lý với thành công, theo dõi được sau tải lại. Tối đa một phiên bản mới hoạt động, lỗi có trạng thái cuối và đường phục hồi. |
| AC8 | Hủy stream giữa chừng rồi thử một stream thành công | Không lưu mảnh rời. Tin cuối xuất hiện đúng một lần sau tải lại. |
| AC9 | Chạy thử triển khai, làm Python hoặc broker mất kết nối rồi quay lui | Chat người với người vẫn dùng được. Đối soát được request, job, dữ liệu mới và chi phí. Có bằng chứng phục hồi. |

## 8. Các quyết định còn mở

| Cần chốt trước | Quyết định và cách chọn |
| --- | --- |
| BE-02 | Đề xuất cấu hình thử local cho deadline, giới hạn đồng thời và hành vi khi hết chỗ. Chọn loại stub và cách truyền context có cấu trúc. Giữ chính sách xử lý lỗi của BE-01. |
| INT-01 | Chốt cơ chế xác thực service, giới hạn byte/token, deadline tích hợp và dữ liệu được gửi. Dùng dữ liệu giả cho đến khi kiểm tra quyền và lọc dữ liệu. |
| DATA-01 | DB hay schema riêng, phiên bản embedding đang dùng, nguồn tệp gốc và thời gian tạm ngưng ghi khi chuyển dữ liệu. |
| MQ-01 | Kho tệp khi triển khai nhiều máy, hạn giữ tệp, giới hạn nhập, số lần retry và cách theo dõi job cho client cũ. |
| OPS-01 | Ngưỡng p95, tỷ lệ lỗi, chất lượng truy xuất và ngân sách chấp nhận được. Chọn sau khi có số đo gốc. |

Tên RPC unary và trường dữ liệu đã có trong [chatbot.proto](../../apps/contracts/proto/chatbot/v1/chatbot.proto). Phần mở rộng như streaming, RPC nghiệp vụ và message RabbitMQ trong hợp đồng mô tả các task về sau.
