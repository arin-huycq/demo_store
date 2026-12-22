# Kiến trúc xử lý chat và kế hoạch chuyển đổi

[Đặc tả](requirements.md) · [Lộ trình](tasks.md) · [Hợp đồng v1](../../docs/contracts/chatbot-v1.md) · [Quyền sở hữu](#ownership)

| Mốc | Điều phối lượt | Chọn nguồn và sinh câu trả lời | Trạng thái |
| --- | --- | --- | --- |
| [Trước BE-01](#legacy) | Listener sau commit, gọi bất đồng bộ | Java | Lịch sử, `5cf98eb` |
| [BE-01](#be01) | Worker Spring và PostgreSQL | Java | Đã triển khai, `7f0061c` |
| [BE-02 và INT-01](#general) | Giữ nguyên BE-01 | Router Java, tùy chọn Python cho GENERAL | Kế hoạch tích hợp |
| [FULL](#full) | Spring kiểm soát quyền và ghi tin | Python chọn nguồn, truy xuất và sinh câu trả lời | Kiến trúc đích |

<a id="legacy"></a>

## Trước BE-01

Ở `5cf98eb`, `MessageCreatedAiListener` gọi `AiChatService.generateReply` sau commit. Việc giao cho executor trong bộ nhớ có thể bị mất khi tiến trình dừng. Worker giữ transaction và khóa hội thoại trong thời gian chờ model. Một lần gửi tiếp theo có thể phải đợi khóa, còn tin đã commit trước lúc đọc lịch sử có thể lọt vào ngữ cảnh của lượt trước. [ADR 0002](../../docs/decisions/0002-ai-reply-queue.md) ghi quyết định thay đổi cơ chế này.

<a id="be01"></a>

## BE-01 · Luồng đang sử dụng

```mermaid
flowchart TB
    Send["MessageService.sendMessage"] --> Write["T1 · Lưu tin USER mới"]
    Write --> Kind{"USER_AI?"}
    Kind -->|"Có"| Job["enqueue · PENDING"]
    Kind -->|"Không"| Event["Cập nhật hội thoại<br/>và phát event"]
    Job --> Event
    Event --> Commit["T1 commit"]
    Commit -->|"Event M1"| After["AFTER_COMMIT"]
    After --> Realtime["Realtime"]
    After --> Notice["Notification"]
    Commit -.->|"Nếu có yêu cầu"| Queue[("ai_reply_requests")]
    Worker["ApplicationReadyEvent<br/>AiReplyWorker.start"] -->|"Theo lịch"| Chat["AiChatService<br/>processNext"]
    Chat --> Claim["AiReplyTransactions<br/>claimNext"]
    Claim -->|"Đọc và nhận lượt"| Queue
    Claim -->|"T2 đã commit, có việc"| Route["AiResponseRouter.route"]
    Route -->|"Kết quả hợp lệ"| Finish["T3 · complete<br/>Ghi A1 và commit"]
    Finish -->|"Event A1"| After
```

[MessageService](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java) lưu câu hỏi mới và lượt xử lý cùng transaction. Sau commit, realtime và thông báo tiêu thụ sự kiện. [Worker](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java) nhận việc theo lịch độc lập với việc giao sự kiện. Mất sự kiện trong tiến trình không làm mất lượt đã lưu.

### Ranh giới transaction

M1 và M2 là hai tin cùng hội thoại C1. A1 là câu trả lời cho M1. T1 ghi tin, T2 cấp quyền xử lý và đọc lịch sử, T3 kiểm tra lại quyền rồi ghi kết quả.

```mermaid
sequenceDiagram
    participant S as API Spring
    participant D as Store DB
    participant W as Worker và AiChatService
    participant R as Router Java
    S->>D: T1 · Khóa ngắn C1, ghi M1 và PENDING
    Note over S,D: Phát event M1 trong T1
    D-->>S: Commit M1 và yêu cầu
    W->>D: T2 · claimNext, nhận M1 và đọc lịch sử
    D-->>W: Commit PROCESSING, attempt 1
    Note over W,R: Worker đã trả connection của T2
    W->>R: route với câu hỏi M1
    S->>D: T1 của M2 · ghi M2 và PENDING
    D-->>S: Commit M2 khi M1 còn chờ
    Note over D,W: M2 chờ M1 kết thúc
    R-->>W: Câu trả lời cho M1
    W->>D: T3 · khóa lượt, kiểm tra quyền, ghi A1
    Note over W,D: Phát event A1 trong T3
    W->>D: Ghi usage và chuyển COMPLETED
    D-->>W: Commit, listener có thể phát A1
    W->>D: Lần nhận tiếp theo có thể lấy M2
```

[Quy trình vận hành BE-01](be-01.md) mô tả lease, lỗi và kiểm tra PostgreSQL. Khi điều tra tin đã lưu nhưng chưa xuất hiện trên trình duyệt, kiểm tra [destination STOMP](../../docs/known-issues.md) và API lịch sử trước khi kết luận về trạng thái xử lý AI.

<a id="general"></a>

## Tích hợp GENERAL qua gRPC

```mermaid
flowchart TB
    W["AiChatService sau T2"] --> F{"FAQ khớp?"}
    F -->|"Có"| FAQ["Java · FAQ"]
    F -->|"Không"| C{"Cache trúng?"}
    C -->|"Có"| Cache["Java · CACHE"]
    C -->|"Không"| B{"Có dữ kiện?"}
    B -->|"Có"| Biz["Java · BUSINESS"]
    B -->|"Không"| R{"RAG khớp?"}
    R -->|"Có"| Rag["Java · RAG"]
    R -->|"Không"| G{"GENERAL<br/>chạy ở đâu?"}
    G -->|"Java"| J["GeneralAnswerGenerator"]
    G -->|"Python"| P["gRPC · GENERAL_ONLY"]
    P --> Py["GeneralAnswerService<br/>và FakeProvider"]
```

[BE-02](tasks.md#be-02) thêm client tại nhánh GENERAL. [Router Java](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java) vẫn có thể dùng embedding trong quá trình tìm RAG. Để kiểm chứng đường gọi mới, cần kiểm soát các nhánh đứng trước GENERAL và quan sát số RPC thực tế.

INT-01 sẽ xác minh trang chat và widget với tiến trình Python dùng `FakeProvider`. Khi quay lui, đổi cấu hình cho lượt mới, giữ nguyên kết quả của các lượt đã hoàn tất và đối soát các lượt còn chạy. Tránh gọi lại Java cho cùng một request có kết quả chưa rõ.

<a id="full"></a>

## FULL · Kiến trúc đích

```mermaid
flowchart TB
    U["React"] -->|"REST"| S["Spring Boot<br/>Chat và admin"]
    S -->|"WebSocket"| U
    S --> Store[("Store DB")]
    S -->|"gRPC · FULL"| P["Python grpc.aio<br/>Router và prompt"]
    P -.->|"GetOrderContext"| S
    P --> Data[("AI DB")]
    P --> Model["Provider"]
    S -->|"Lệnh nhập tài liệu"| MQ["RabbitMQ"]
    MQ -->|"ImportDocument"| W["Worker Python<br/>Nhập tài liệu"]
    W -->|"Sự kiện kết quả"| MQ
    MQ -->|"Trạng thái job"| S
    W --> Data
    W --> Model
    S -->|"Ghi tệp"| File[("Kho tệp")]
    W -->|"Đọc theo object_key"| File
```

[ADR 0001](../../docs/decisions/0001-grpc-chat.md) phân tách chat unary với xử lý tài liệu nền. `FULL`, `GetOrderContext` và hàng đợi nhập tài liệu cần được triển khai và nghiệm thu theo từng mốc. Cơ chế RabbitMQ hiện có cho realtime là luồng riêng.

<a id="ownership"></a>

## Phân công trách nhiệm

| Thành phần | Hiện tại và bước thử GENERAL | Khi chuyển sang FULL |
| --- | --- | --- |
| [MessageService](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java), [MessageMapper](../../apps/api/src/main/resources/mapper/MessageMapper.xml), [ConversationMapper](../../apps/api/src/main/resources/mapper/ConversationMapper.xml) | Spring lưu tin, kiểm tra quyền, quản lý thứ tự | Giữ ở Spring |
| `MessageCreatedAiListener` | Đã bỏ từ BE-01 | Worker Spring tiếp tục đọc hàng đợi DB |
| [AiReplyWorker](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java), [AiReplyRequestMapper](../../apps/api/src/main/resources/mapper/AiReplyRequestMapper.xml) | Nhận việc, quản lý lease và quét quá hạn | Giữ ở Spring |
| [AiChatService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java) | Điều phối `claimNext → route → complete/fail` | Giữ ở Spring. Đoạn gọi router của lượt FULL sẽ gọi client gRPC |
| [AiReplyTransactions](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java), [AiMessageCommandService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiMessageCommandService.java) | Xác minh lượt, ghi kết quả và phát sự kiện | Spring giữ transaction chat. Việc ghi cache AI sẽ thuộc Python |
| [Realtime dispatcher](../../apps/api/src/main/java/com/quochuy/chat/message/realtime/MessageCreatedRealtimeDispatcher.java), [notification listener](../../apps/api/src/main/java/com/quochuy/notification/listener/MessageCreatedNotificationListener.java) | Cập nhật realtime và thông báo | Giữ ở Spring |
| [AiResponseRouter](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java) | Java chọn nguồn và chuyển riêng GENERAL khi bật cấu hình | Python chọn nguồn cho lượt FULL |
| [FaqMatcherService](../../apps/api/src/main/java/com/quochuy/ai/faq/FaqMatcherService.java), [AiAnswerCacheService](../../apps/api/src/main/java/com/quochuy/ai/cache/service/AiAnswerCacheService.java) | Java tra cứu FAQ và cache | Python quản lý luật, phạm vi dùng lại và dữ liệu AI |
| [AiBusinessContextResolver](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java), [BusinessLlmAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/business/BusinessLlmAnswerGenerator.java) | Java phân loại, dữ kiện thật còn thiếu | Python phân loại và tạo câu trả lời. Spring cấp dữ kiện đã kiểm tra quyền |
| [HybridRagRetriever](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java), [RagAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/rag/answer/RagAnswerGenerator.java), [EmbeddingService](../../apps/api/src/main/java/com/quochuy/ai/embedding/EmbeddingService.java) | Java truy xuất tài liệu, gọi embedding và model | Python sở hữu truy xuất, embedding và trả lời theo tài liệu |
| [DefaultAiPromptBuilder](../../apps/api/src/main/java/com/quochuy/ai/prompt/DefaultAiPromptBuilder.java), [GeneralLlmAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/general/GeneralLlmAnswerGenerator.java) | Java đang dựng prompt. Đợt thử gọi Python dùng FakeProvider | Python dựng prompt và gọi model theo từng nghiệp vụ |
| [RagImportService](../../apps/api/src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java) | Luồng nhập hiện nằm ở API Java | Lộ trình MQ riêng chuyển xử lý nặng sang worker Python. Spring giữ API admin và trạng thái hiển thị |

Việc chuyển quyền ghi dữ liệu AI yêu cầu đối soát bản sao, quyền truy cập, lưu lượng thử và phương án quay lui theo [đặc tả](requirements.md). Chỉ loại bỏ đường Java sau khi hoàn tất các bước này.
