# Chatbot Python · Từ router Java đến FULL

[Lộ trình ba mốc](tasks.md) · [Yêu cầu](requirements.md) · [Hợp đồng unary](../../docs/contracts/chatbot-v1.md#generate-reply) · [Trách nhiệm theo thành phần](#ownership)

**Điểm chuyển đổi duy nhất** nằm trong [AiChatService.processNext](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java#L34), giữa lúc nhận việc và lúc ghi kết quả. Hiện Spring gọi `AiResponseRouter.route`. Với `FULL`, Spring giao trọn lượt cho Python qua gRPC. Spring giữ trách nhiệm gửi, lưu và phát tin của BE-01.

<a id="legacy"></a>

## Trước BE-01

Ở `5cf98eb`, `MessageCreatedAiListener` gọi `AiChatService.generateReply` sau commit. Việc giao cho executor trong bộ nhớ có thể bị mất khi tiến trình dừng. Worker giữ transaction và khóa hội thoại trong thời gian chờ model. Một lần gửi tiếp theo có thể phải đợi khóa, còn tin đã commit trước lúc đọc lịch sử có thể lọt vào ngữ cảnh của lượt trước. [ADR 0002](../../docs/decisions/0002-ai-reply-queue.md) ghi quyết định thay đổi cơ chế này.

<a id="be01"></a>

## BE-01 · Luồng đang sử dụng

| Thời điểm | Xử lý |
| --- | --- |
| T1 · Ghi tin | [MessageService](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java#L38) kiểm tra thành viên, lưu tin USER mới và yêu cầu `PENDING` cùng transaction cho `USER_AI`. Sau commit, listener xử lý realtime và thông báo. |
| T2 · Nhận việc | [AiReplyWorker](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java#L50) chạy theo lịch. [AiReplyTransactions.claimNext](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java) nhận lượt đầu đủ điều kiện, tăng attempt, đặt lease và đọc lịch sử đến đúng câu hỏi. |
| Sau T2 | Spring đã trả connection. [AiResponseRouter](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java#L63) xét FAQ → CACHE → BUSINESS → RAG → GENERAL trong Java. [Python FULL](../../apps/chatbot/README.md#py-01) chạy độc lập. |
| T3 · Ghi kết quả | Spring kiểm tra lại claim, quyền và câu hỏi rồi ghi tin, cache nếu đủ điều kiện, usage và `COMPLETED`. Nếu rollback, listener sau commit không phát tin AI. |

M1 và M2 thuộc cùng hội thoại. Khi M1 chờ model, M2 có thể commit nhưng phải chờ M1 kết thúc để được nhận xử lý. Hội thoại khác có thể tiếp tục với worker rảnh. Xem [kịch bản PostgreSQL](be-01.md#powershell) và [vấn đề STOMP cần kiểm chứng](../../docs/known-issues.md#chat-stomp).

<a id="general"></a>
<a id="full"></a>

## FULL · Luồng tích hợp đầu tiên

[Mốc 1](tasks.md#moc-1) kiểm thử Python độc lập theo [thiết kế dịch vụ AI](moc-1-python-ai.md). [Mốc 2](tasks.md#moc-2) nối Spring vào cùng RPC cho cả năm nguồn. [Mốc 3](tasks.md#moc-3) chuyển quyền ghi dữ liệu và luồng nhập tài liệu. Ba mốc dùng chung một kiến trúc đích.

```mermaid
sequenceDiagram
    participant S as AiChatService
    participant T as AiReplyTransactions
    participant C as ChatbotGrpcClient (dự kiến)
    participant P as Python AI Router
    participant M as Provider
    S->>T: claimNext
    T-->>S: T2 đã commit, trả AiReplyWork
    S->>C: Câu hỏi, lịch sử đã lọc và thời gian còn lại
    C->>P: GenerateReply(FULL) với request_id và attempt
    P->>P: FAQ → CACHE → BUSINESS → RAG → GENERAL
    opt Cần embedding hoặc sinh câu trả lời
        P->>M: Gọi trong thời gian còn lại
        M-->>P: Kết quả và usage nếu có
    end
    P-->>C: Phản hồi hoặc lỗi RPC
    C-->>S: Kết quả đã kiểm tra hoặc mã lỗi đã lọc
    alt Phản hồi hợp lệ
        S->>T: complete với work gốc, kiểm tra lại quyền ghi
    else Lỗi hoặc phản hồi sai
        S->>T: fail nếu claim còn hiệu lực
    end
```

- **Bên trong Python.** [ChatService](moc-1-python-ai.md#modules) điều phối một lượt. [AiRouter](moc-1-python-ai.md#luong-full) chọn câu trả lời có sẵn hoặc chuyển ngữ cảnh cho ChatService dựng prompt và gọi model. Ghi nhận cả lần embedding đã dùng để truy xuất khi nguồn cuối là GENERAL.
- **Chọn một đường cho mỗi lượt.** Khi chọn Python, bỏ qua toàn bộ `AiResponseRouter` của Java. Kể cả câu khớp FAQ hoặc cache cũng gửi một RPC. Khi khớp hai nguồn này, Python trả lời ngay và không gọi model. Khi chọn Java để đối chiếu hoặc quay lui, chạy luồng BE-01 và gửi 0 RPC.
- **Giữ đúng ngữ cảnh.** Client dự kiến nhận [AiReplyWork](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java) và chỉ gửi các trường [được phép](../../docs/contracts/chatbot-v1.md#generate-reply). Dùng ID tin USER và `attempt` từ claim. Tách tin cuối thành câu hỏi, giữ tối đa 19 tin USER trước đó. Không đọc lại lịch sử mới nhất hoặc ghép prompt phía Java.
- **Kiểm tra hai lần.** Client đối chiếu ID, attempt, nội dung, nguồn và usage với request. T3 dùng claim gốc để kiểm tra trạng thái, lease, quyền, trợ lý và câu hỏi tại thời điểm ghi. Nếu mất quyền ghi, bỏ kết quả. Khi RPC lỗi, không chạy thêm router Java cho lượt đó.
- **Giữ ranh giới dữ liệu.** Python quản lý cache và usage chi tiết của lượt `FULL`. Spring lưu kết quả giao tiếp và liên kết tin. Với BUSINESS, Python chỉ dùng dữ kiện đã được Spring cho phép. Ở mốc 1 dùng dữ kiện giả. Mốc 2 dùng RPC ngược về Spring.

<a id="ownership"></a>

## Phân công trách nhiệm

| Thành phần | Hiện tại ở BE-01 | Khi chuyển sang FULL |
| --- | --- | --- |
| [MessageService](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java), [MessageMapper](../../apps/api/src/main/resources/mapper/MessageMapper.xml), [ConversationMapper](../../apps/api/src/main/resources/mapper/ConversationMapper.xml) | Spring lưu tin, kiểm tra quyền, quản lý thứ tự | Giữ ở Spring |
| `MessageCreatedAiListener` | Đã bỏ từ BE-01 | Worker Spring tiếp tục đọc hàng đợi DB |
| [AiReplyWorker](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java), [AiReplyRequestMapper](../../apps/api/src/main/resources/mapper/AiReplyRequestMapper.xml) | Nhận việc, quản lý lease và quét quá hạn | Giữ ở Spring |
| [AiChatService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java) | Điều phối `claimNext → route → complete/fail` | Giữ ở Spring. Đoạn gọi router của lượt FULL sẽ gọi client gRPC |
| [AiReplyTransactions](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java), [AiMessageCommandService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiMessageCommandService.java) | Xác minh lượt, ghi kết quả và phát sự kiện | Spring giữ transaction chat. Việc ghi cache AI sẽ thuộc Python |
| [Realtime dispatcher](../../apps/api/src/main/java/com/quochuy/chat/message/realtime/MessageCreatedRealtimeDispatcher.java), [notification listener](../../apps/api/src/main/java/com/quochuy/notification/listener/MessageCreatedNotificationListener.java) | Cập nhật realtime và thông báo | Giữ ở Spring |
| [AiResponseRouter](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java) | Java chọn và xử lý cả năm nguồn | Python chọn nguồn cho lượt FULL |
| [FaqMatcherService](../../apps/api/src/main/java/com/quochuy/ai/faq/FaqMatcherService.java), [AiAnswerCacheService](../../apps/api/src/main/java/com/quochuy/ai/cache/service/AiAnswerCacheService.java) | Java tra cứu FAQ và cache | Python quản lý luật, phạm vi dùng lại và dữ liệu AI |
| [AiBusinessContextResolver](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java), [BusinessLlmAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/business/BusinessLlmAnswerGenerator.java) | Java phân loại, dữ kiện thật còn thiếu | Python phân loại và tạo câu trả lời. Spring cấp dữ kiện đã kiểm tra quyền |
| [HybridRagRetriever](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java), [RagAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/rag/answer/RagAnswerGenerator.java), [EmbeddingService](../../apps/api/src/main/java/com/quochuy/ai/embedding/EmbeddingService.java) | Java truy xuất tài liệu, gọi embedding và model | Python sở hữu truy xuất, embedding và trả lời theo tài liệu |
| [DefaultAiPromptBuilder](../../apps/api/src/main/java/com/quochuy/ai/prompt/DefaultAiPromptBuilder.java), [GeneralLlmAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/general/GeneralLlmAnswerGenerator.java) | Java đang dựng prompt. Server thử dùng FakeProvider riêng | Python dựng prompt và gọi model theo từng nghiệp vụ |
| [RagImportService](../../apps/api/src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java) | Luồng nhập hiện nằm ở API Java | Mốc 3 chuyển nghiệp vụ nhập sang Python. Spring giữ API admin và quyền truy cập |

Giữ sẵn đường Java để có thể chuyển các lượt mới về Java cho đến khi hoàn tất [đối soát và diễn tập quay lui](requirements.md#rollback). Mốc 2 nối `GetOrderContext` về Spring. Streaming và [job tài liệu lớn qua RabbitMQ](../../docs/contracts/chatbot-v1.md#document-jobs) là các phần mở rộng độc lập. RabbitMQ hiện có cho realtime là luồng riêng.
