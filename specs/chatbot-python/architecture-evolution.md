# Demo Store · Từ Spring Event đến dịch vụ AI Python

**Ai gọi `AiChatService`?** Trước BE-01, `MessageCreatedAiListener` gọi service sau khi tin người dùng được commit. Từ BE-01, `AiReplyWorker` gọi `AiChatService.processNext()` theo lịch. Service tìm việc trong PostgreSQL rồi mới gọi `AiResponseRouter`. Nếu lần theo `MessageCreatedRealtimeDispatcher.publish()`, bạn sẽ đi đến WebSocket.

**Phần nào sẽ chuyển sang Python?** Spring tiếp tục quản lý **lượt chat**. Python dần tiếp quản việc **tạo câu trả lời**. Hai mốc dễ nhầm là đổi cách giao việc cho worker và đổi nơi chạy nghiệp vụ AI. Demo Store đã thực hiện mốc đầu.

[1 · Java cũ](#legacy) · [2 · BE-01 hiện tại](#be01) · [3 · GENERAL qua gRPC](#general) · [4 · Python điều phối AI](#full) · [Bảng trách nhiệm](#ownership) · [Ôn tập](#review)

## Bản đồ chuyển đổi

```mermaid
flowchart TB
    A["1 · Java cũ tại 5cf98eb<br/>Listener gọi AI sau commit"]
    B["2 · BE-01 hiện tại<br/>Worker nhận việc từ PostgreSQL<br/>Router Java chọn nguồn"]
    C["3 · BE-02 và INT-01 dự kiến<br/>Router Java chỉ chuyển GENERAL sang Python"]
    D["4 · Đích FULL<br/>Spring giữ lượt chat<br/>Python chọn nguồn và sinh câu trả lời"]
    A -->|"Lưu việc bền vững, rút ngắn transaction"| B
    B -->|"Kiểm chứng gRPC bằng FakeProvider"| C
    C -->|"Chuyển từng nghiệp vụ và dữ liệu AI"| D
```

Bốn mục dưới đây là **bốn trạng thái kiến trúc**. Số mục độc lập với số giai đoạn trong [roadmap](tasks.md). Tài liệu lấy mốc nhánh `react-spring-python` sau BE-01. Server Python PY-01 đã chạy được độc lập. Việc nối nó vào Spring và chế độ `FULL` vẫn thuộc kế hoạch.

### Một ví dụ dùng xuyên suốt

| Ký hiệu | Dữ liệu giả | Điều cần quan sát |
| --- | --- | --- |
| M1 | An gửi “Gỗ sồi có đặc điểm gì?” vào hội thoại C1 | Giả sử router cần thời gian để trả lời. |
| M2 | An gửi tiếp “Loại gỗ này có hợp làm bàn ăn không?” vào C1 | M2 có thể lưu ngay không? Khi nào AI được xử lý M2? |
| M3 | Bình gửi một câu hỏi vào C2 | C2 có phải đợi C1 không? |
| A1, A2 | Hai tin AI tương ứng với M1, M2 | Nếu worker gặp sự cố, hệ thống biết tin nào đã được trả lời bằng cách nào? |

M1, C1 và A1 là tên viết tắt cho các UUID khác nhau. Các mốc thời gian trong ví dụ chỉ minh họa thứ tự. **Lưu thành công một tin USER** và **tạo thành công câu trả lời AI** là hai kết quả riêng.

<a id="legacy"></a>

## 1. Java cũ · Listener giao việc trong bộ nhớ

**Mốc đối chiếu** · Commit `5cf98eb`. Ở mốc này repo đã có Python và Protobuf, nhưng luồng chat của cửa hàng vẫn chạy trong Java.

### 1.1. Một sự kiện có nhiều nơi nhận

```mermaid
flowchart TB
    UI["React gửi M1"] --> S["MessageService.sendMessage<br/>Ghi M1 và phát event"]
    S -->|"Khi commit thành công"| After["AFTER_COMMIT"]
    After --> RT["Realtime<br/>Phát qua STOMP"]
    After --> L["MessageCreatedAiListener<br/>handle"]
    After --> N["Notification<br/>Tìm người nhận"]
    L --> Filter{"USER trong<br/>USER_AI?"}
    Filter -->|"Không"| Ignore["Dừng nhánh AI"]
    Filter -->|"Có"| Async["AiChatService<br/>generateReply · @Async"]
    Async --> R["AiResponseRouter.route"]
    R --> A["Ghi A1 và phát sự kiện mới"]
```

1. `MessageService.sendMessage()` xác thực thành viên rồi upsert M1. Với tin mới, nó cập nhật hội thoại, trạng thái đã đọc và gọi `publishEvent()` **trong transaction**.
2. `@TransactionalEventListener(AFTER_COMMIT)` điều khiển thời điểm các listener xử lý sự kiện. Các nhánh realtime, notification và AI có trách nhiệm riêng. Không có lời gọi từ dispatcher WebSocket sang listener AI.
3. `MessageCreatedAiListener.handle()` bỏ qua tin do AI tạo, hội thoại không tồn tại và hội thoại khác `USER_AI`. Nhờ đó sự kiện của A1 không bắt đầu một vòng trả lời tiếp theo.
4. Listener gọi `generateReply(conversationId, userMessageId)` qua Spring proxy. `@Async` giao việc cho executor. `@Transactional` trên phương thức này mở một transaction khác ở thread xử lý AI.

**Ưu điểm** là đường gọi ngắn và ít thành phần. Khi API đang chạy bình thường, listener có thể giao việc ngay sau commit. **Khoảng trống khi có sự cố** nằm giữa lúc M1 đã bền vững trong DB và lúc worker hoàn tất. Nếu JVM dừng sau commit nhưng trước khi executor chạy, database có M1 mà chưa có bản ghi cho biết AI còn phải xử lý M1.

### 1.2. Vì sao HTTP của M1 đã thành công nhưng M2 vẫn có thể chờ?

```mermaid
sequenceDiagram
    participant S as API gửi tin
    participant W as Worker Java
    participant D as PostgreSQL
    participant L as Model
    S->>D: Lưu M1 và commit
    S->>W: Listener giao M1 qua @Async
    W->>D: Mở transaction, đọc M1
    W->>D: Khóa C1 bằng FOR UPDATE và đọc lịch sử
    W->>L: Gọi embedding hoặc LLM
    Note over W,D: Connection và khóa C1 vẫn bị giữ
    S->>D: M2 cần ghi vào C1
    Note over S,D: Thao tác xung đột phải chờ
    L-->>W: Trả kết quả
    W->>D: Ghi A1, usage và commit
    D-->>S: M2 có thể tiếp tục
```

Đây là một thứ tự có thể xảy ra. `@Async` cho phép thread HTTP tiếp tục trong khi worker làm việc. Worker vẫn giữ tài nguyên của transaction riêng qua suốt lời gọi model. Ví dụ, `updateLastMessage` của M2 cần cập nhật hàng C1 đang bị khóa. Một `SELECT` thông thường vẫn có thể đọc phiên bản đã commit. Chỉ một bên chờ như hình chưa phải tình huống deadlock.

| Khái niệm | Trong ví dụ này |
| --- | --- |
| Thread | Luồng Java đang thực thi. Đổi thread không tự đóng transaction của worker. |
| Connection | Kết nối mà worker mượn từ Hikari để làm việc với PostgreSQL. Nếu nhiều worker giữ hết pool, C2 cũng có thể phải chờ mượn kết nối. |
| Transaction | Phạm vi dữ liệu cùng commit hoặc cùng rollback. Trước BE-01, phạm vi này bao cả thời gian chờ model. |
| Row lock | Khóa trên một hàng. PostgreSQL giải phóng khóa C1 khi transaction giữ khóa kết thúc. |

**Một lịch chạy khác cũng có vấn đề.** Nếu M2 commit *trước khi* worker M1 đọc lịch sử, `findRecentUserMessages(conversationId, 20)` có thể lấy cả M2. Router nhận M1 làm tin đích nhưng bộ dựng prompt có thể xem M2 là câu mới nhất. Khóa hàng giúp các thao tác ghi tuần tự tại một thời điểm. Nó không xác định câu hỏi nào phải được xử lý trước.

### 1.3. Đọc lại mã cũ mà không đổi nhánh

Từ thư mục `demo_store`, hai lệnh chỉ đọc sau cho thấy ai giao việc và transaction bao quanh đoạn nào.

```powershell
git show 5cf98eb:apps/api/src/main/java/com/quochuy/ai/chat/listener/MessageCreatedAiListener.java
git show 5cf98eb:apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java
```

**Lý do chuyển sang BE-01** · Cần lưu ý định trả lời cùng M1, xác định đúng lượt và kết thúc transaction trước khi chờ model. Nếu chỉ thay `chatModel.call()` bằng gRPC ngay trong transaction cũ, thời gian chờ mạng vẫn kéo dài thời gian giữ khóa.

<a id="be01"></a>

## 2. BE-01 · Spring lưu công việc rồi xử lý bằng worker

**Đang có trong mã Java** · Mỗi tin USER mới thuộc `USER_AI` tạo một yêu cầu bền vững. Spring vẫn chọn nguồn và gọi model. Điểm thay đổi là cách Spring biết có việc cần làm.

### 2.1. Đặt hai cơ chế giao việc cạnh nhau

```mermaid
flowchart TB
    subgraph Old["Trước BE-01 · Giao việc qua event"]
        direction TB
        O1["Lưu M1"] --> O2["Commit và chạy listener AI"]
        O2 --> O3["Executor nhận lệnh generateReply"]
        O3 --> O4["Router Java trong transaction"]
    end
    subgraph New["BE-01 · Giao việc qua DB"]
        direction TB
        B1["Lưu M1 và yêu cầu PENDING"] --> B2["Commit cả hai"]
        B2 --> B3["Worker nhận việc và commit"]
        B3 --> B4["Router Java ngoài transaction"]
    end
```

**Nếu tiến trình tắt ngay sau lần commit đầu tiên, khi khởi động lại Spring sẽ đọc gì?** Ở luồng cũ, chỉ nhìn vào M1 trong `messages` thì chưa biết tin đã được trả lời, đang chờ hay bị bỏ sót. Ở BE-01, `ai_reply_requests.status` ghi rõ trạng thái hiện tại. Worker chỉ tìm những hàng đủ điều kiện.

### 2.2. Sau khi M1 được lưu, realtime và AI đi hai đường nào?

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

Các mũi tên từ T1 diễn tả **điều gì trở nên khả dụng sau commit**. Commit không gọi `AiReplyWorker.start()`. Khi ứng dụng sẵn sàng, Spring đã gọi `start()` để đăng ký các tác vụ nền. Một worker có thể nhận M1 trước cả khi trình duyệt nhận xong HTTP response. Sơ đồ lược bớt nhánh gửi trùng và các lần rollback.

| Điểm đọc trong source | Trách nhiệm và điều kiện dừng |
| --- | --- |
| [MessageService.sendMessage](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java) | Kiểm tra thành viên, khóa ngắn nếu là hội thoại AI, upsert tin. Chỉ `savedMessage.isInserted()` mới dẫn tới ghi việc, cập nhật tin cuối, trạng thái đọc và phát event. `enqueue` chỉ chạy cho `USER_AI`. |
| [AiReplyWorker.start](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyWorker.java) | Đăng ký hai tác vụ nhận việc theo mặc định. Mỗi tác vụ đợi 500 ms **sau khi lần trước kết thúc**. Một tác vụ riêng gọi `expireLeases` mỗi giây sau lần quét trước. |
| [AiChatService.processNext](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java) | Từ chối chạy trong transaction ngoài. Gọi `claimNext`, trả về ngay nếu rỗng. Nếu có việc thì gọi `route` rồi `complete` hoặc `fail`. |
| [AiReplyTransactions](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java) | Mỗi lời gọi công khai từ service điều phối đi qua proxy Spring để giới hạn thời gian mở transaction. `claimNext` đọc dữ liệu, `complete` xác minh và ghi, `fail` đóng lượt lỗi còn hiệu lực. |
| [AiReplyClaim](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyClaim.java) và [AiReplyWork](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java) | Claim mang ID câu hỏi, ID hội thoại, số thứ tự và attempt. Work mang thêm hội thoại và danh sách USER. `question()` lấy phần tử cuối, đã được đối chiếu với ID tin đích. |

### 2.3. Nhánh realtime kết thúc ở đâu?

```mermaid
flowchart TB
    E["MessageCreatedEvent của M1 hoặc A1<br/>sau khi transaction commit"] --> Switch{"Bật RabbitMQ cho chat?"}
    Switch -->|"Tắt"| L["MessageCreatedRealtimeListener"]
    Switch -->|"Bật"| B["MessageCreatedRabbitBridge"]
    B --> Q["RabbitMQ AMQP"]
    Q --> C["MessageCreatedRealtimeConsumer"]
    L --> D["MessageCreatedRealtimeDispatcher.publish"]
    C --> D
    D --> Read["Tìm tin đã commit theo messageId"]
    Read --> Msg["message.created<br/>Gửi tới topic hội thoại"]
    Read --> Side["conversation.updated<br/>Gửi tới từng thành viên"]
    Msg -.->|"Nếu nhận được"| Thread["React làm mới lịch sử tin"]
    Side -.->|"Nếu nhận được"| Sidebar["React làm mới danh sách hội thoại"]
```

[Payload nội bộ](../../apps/api/src/main/java/com/quochuy/chat/message/realtime/MessageCreatedRealtimePayload.java) mang ID tin, ID hội thoại, ID người gửi và cờ AI. [Dispatcher](../../apps/api/src/main/java/com/quochuy/chat/message/realtime/MessageCreatedRealtimeDispatcher.java) đọc lại nội dung đã lưu, tạo `MessageResponse` và bọc trong `WsEnvelope`. [Publisher STOMP](../../apps/api/src/main/java/com/quochuy/websocket/publisher/StompChatRealtimePublisher.java) gửi thông điệp. [Listener thông báo](../../apps/api/src/main/java/com/quochuy/notification/listener/MessageCreatedNotificationListener.java) nhận event riêng và loại người gửi khỏi danh sách nhận.

**Điểm cần kiểm chứng trên giao diện.** Java đang phát tới `/topic/conversations.{id}` trong khi [React](../../apps/web/src/chat.tsx) đăng ký `/topic/conversations/{id}`. Dấu chấm và dấu gạch chéo khác nhau. Việc nhìn thấy M1 sau khi gửi chưa chứng minh WebSocket đã hoạt động, vì `onSuccess` của HTTP cũng làm mới lịch sử. Khi kết nối bị ngắt, React còn định kỳ tải lại tin. [Sidebar](../../apps/web/src/realtime.tsx) đăng ký riêng `/user/queue/conversations`.

Nếu WebSocket mất kết nối, worker vẫn có thể nhận M1 và lưu A1. Theo chiều ngược lại, nếu tạm dừng worker, M1 vẫn có thể xuất hiện trên UI và yêu cầu vẫn ở `PENDING`. Hai tình huống này giúp phân biệt lỗi **phân phối tin** với lỗi **sinh câu trả lời**.

### 2.4. Ba transaction cho một lượt thành công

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

**T1 · Gửi tin.** [lockAiById](../../apps/api/src/main/resources/mapper/ConversationMapper.xml) dùng `FOR NO KEY UPDATE` trên hàng `USER_AI`. Hai request cùng C1 lần lượt nhận khóa trước khi cấp số thứ tự. Nếu ghi yêu cầu thất bại, cả M1 và yêu cầu rollback. Giao dịch kết thúc trước khi AI xử lý.

**T2 · Nhận việc.** [claimNext](../../apps/api/src/main/resources/mapper/AiReplyRequestMapper.xml) lấy tối đa một lượt, chuyển trạng thái, tăng attempt và đặt thời hạn. Java đọc lại hội thoại, quyền và [lịch sử đến đúng lượt](../../apps/api/src/main/resources/mapper/MessageMapper.xml). M1 không thể dùng M2 làm câu hỏi dù worker bắt đầu sau khi cả hai đã commit.

**Giữa T2 và T3 · Tạo câu trả lời.** Router có thể truy vấn FAQ, cache và dữ liệu RAG. Từng thao tác SQL có thể mượn connection. Khi chờ embedding hoặc LLM, không có transaction bao ngoài giữ connection của T2. Thread Java vẫn bận khi gọi model đồng bộ. Đặt `@Transactional` lên toàn bộ `processNext()` sẽ phá vỡ ranh giới này, nên mã còn kiểm tra trạng thái transaction lúc vào method.

**T3 · Hoàn tất.** Spring kiểm tra đúng lượt còn hạn, trợ lý, tin đích, nội dung và quyền thành viên. [AiMessageCommandService.createAiMessage](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiMessageCommandService.java) yêu cầu transaction sẵn có qua `MANDATORY`. Nó ghi A1, cập nhật hội thoại và phát event. Sau đó Spring ghi cache nếu phù hợp, usage và `COMPLETED`. Nếu bước cuối thất bại, T3 rollback cả A1 và cập nhật tin cuối. Listener `AFTER_COMMIT` không phát A1. Service điều phối gọi `fail` trong transaction riêng nếu lượt còn hiệu lực.

### 2.5. Nâng cao · Thứ tự, chống trùng và phục hồi

Trong [DDL của BE-01](../../apps/api/src/main/resources/db/be01-ai-reply-requests.sql), `messages` chứa nội dung, còn `ai_reply_requests` chứa trạng thái xử lý. Một tin USER thuộc chat người với người không có yêu cầu AI. Một yêu cầu có thể chưa có tin đáp.

```mermaid
erDiagram
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ AI_REPLY_REQUESTS : orders
    MESSAGES ||--o| AI_REPLY_REQUESTS : user_message_id
    MESSAGES o|--o| AI_REPLY_REQUESTS : assistant_message_id
    MESSAGES {
        uuid message_id PK
        uuid conversation_id FK
        uuid sender_user_id
        string sender_type
        string client_message_id
        string content
    }
    AI_REPLY_REQUESTS {
        uuid user_message_id PK, FK
        uuid conversation_id FK
        bigint turn_no
        string status
        int attempt
        timestamp lease_until
        uuid assistant_message_id FK, UK
        string error_code
    }
```

Đây là sơ đồ rút gọn. Hai đường giữa `messages` và `ai_reply_requests` biểu diễn **hai vai trò của cùng một bảng**. Theo `user_message_id` ta tìm câu hỏi. Theo `assistant_message_id` ta tìm câu trả lời đã lưu. Liên kết thứ hai chỉ có giá trị khi lượt đã `COMPLETED`.

| Vấn đề | Cơ chế | Ví dụ |
| --- | --- | --- |
| Client gửi lại sau khi mất HTTP response | Khóa duy nhất theo `sender_user_id` và `client_message_id`. [UPSERT](../../apps/api/src/main/resources/mapper/MessageMapper.xml) chỉ gán lại cùng client ID khi trùng. | Trả về M1 cũ với `isInserted() = false`. Nội dung cũ được giữ. Không phát event USER lần hai. |
| Một tin bị đưa vào hàng đợi hai lần | `user_message_id` là khóa chính. `enqueue` dùng `ON CONFLICT DO NOTHING`. | Hai lần enqueue M1 vẫn chỉ có một yêu cầu. |
| Worker khác đang khóa M1 | `SKIP LOCKED` bỏ qua dòng đang bị khóa. `NOT EXISTS` loại mọi lượt còn tiền nhiệm `PENDING` hoặc `PROCESSING` trong cùng hội thoại. | Worker 2 có thể nhận M3 của C2. Nếu chỉ dùng `SKIP LOCKED`, nó có thể chọn nhầm M2. |
| Hai worker cùng muốn xử lý C1 | Unique index có điều kiện giới hạn một hàng `PROCESSING` trên mỗi hội thoại. | C1 và C2 có thể chạy đồng thời. M2 đợi M1 kết thúc. |
| Kết quả cũ hoặc trùng | `lockActive` kiểm tra ID, hội thoại, `attempt`, trạng thái và thời hạn. `complete` kiểm tra lại lúc cập nhật. | Worker thua không thể lưu thêm A1. Nếu hết hạn trong lúc ghi, cập nhật 0 hàng làm T3 rollback. |

`turn_no` do PostgreSQL cấp trên toàn bảng. Trong C1 có thể có lượt 41 và 43, xen giữa là lượt 42 của C2. Thứ tự được xác định khi gửi trong từng hội thoại, không dựa vào đồng hồ máy khách. Lịch sử cũ trước BE-01 chưa có số lượt được xếp trước các lượt mới. Java lấy tối đa 20 tin USER gồm cả tin đích.

```mermaid
stateDiagram-v2
    [*] --> PENDING : T1 commit
    PENDING --> PROCESSING : Nhận việc và tăng attempt
    PROCESSING --> COMPLETED : T3 commit cùng tin đáp
    PROCESSING --> FAILED : Lỗi, mất quyền hoặc hết hạn
    COMPLETED --> [*]
    FAILED --> [*]
```

Sơ đồ thể hiện các chuyển trạng thái logic. Nếu ngay trong T2 Java phát hiện thiếu quyền, transaction có thể commit thẳng kết quả `FAILED` mà tiến trình khác chưa từng nhìn thấy `PROCESSING`.

**Lease** là khoảng thời gian worker có quyền hoàn tất một lượt, mặc định 120 giây tính từ lúc nhận. **Attempt** là số lần được cấp quyền xử lý, ban đầu bằng 0 và lên 1 khi nhận lần đầu. BE-01 không tự cấp lần thứ hai sau khi mất worker. Các test có thể mô phỏng một phiên bản mới để kiểm tra kết quả cũ bị loại.

| Thời điểm minh họa | C1 nếu M1 thành công | C1 nếu worker mất sau T2 |
| --- | --- | --- |
| 0 giây | M1 thành `PROCESSING`, attempt 1 | Cùng trạng thái |
| 1 giây | M2 đã commit `PENDING` | M2 vẫn lưu được |
| 2 giây | Worker rảnh có thể nhận M3 ở C2 | C2 cũng có thể tiếp tục |
| 8 giây | A1 commit. M2 đủ điều kiện chạy. | M1 vẫn chiếm lượt đầu C1. |
| 120 giây | M1 đã kết thúc | M1 mất quyền ghi kể cả khi chưa quét. |
| Lần quét sau | Không thay đổi M1 | `expireLeases` ghi `FAILED / LEASE_EXPIRED`. M2 có thể được nhận. |

Nếu worker mất **trước khi T2 commit**, transaction nhận việc rollback và M1 còn `PENDING`. Nếu mất **sau T3 commit**, A1 đã lưu và worker không nhận lại M1. Nếu mất **giữa hai thời điểm đó**, provider có thể đã tính phí. Vì vậy lượt hết hạn được đóng, người dùng có thể gửi tin mới với client ID mới. Việc hết lease tự nó không dừng một SDK đang chờ mạng.

**Cách đọc kết quả** · Khi M2 đến trước A1, UI có thể hiển thị M1 → M2 → A1 → A2. Đó là thứ tự lưu tin. Hàng đợi vẫn xử lý M1 trước M2, và liên kết trong DB vẫn là M1 → A1, M2 → A2.

### 2.6. Bằng chứng của BE-01 và giới hạn

[Kết quả đã ghi nhận](be-01.md#powershell) gồm 5 unit test và 14 ca tích hợp PostgreSQL, tổng cộng **19/19 đạt** ngày 22/12/2026. Trong [Be01IT](../../apps/api/src/test/java/com/quochuy/ai/chat/Be01IT.java), đọc `slowRouterHoldsNoConnectionAndIndependentChatCanFinish`. Lúc router giả giữ M1, thread không có transaction, Hikari báo 0 connection bận ở thời điểm kiểm tra, M2 đã commit và M3 hoàn tất. `restartedSchedulerRecoversExpiredAndPendingTurnsFromTheDatabase` mô phỏng thay worker trong cùng JVM.

Cái giá của polling là truy vấn cả lúc rảnh và có thể phải đợi đến lần quét kế tiếp. Nếu mọi thread gọi model đều bị treo, bộ quét vẫn có thể đóng lượt hết hạn nhưng việc mới cần một worker rảnh. **Mốc tiếp theo** là kiểm tra lại các tính chất trên khi lời gọi đi qua mạng và có deadline.

<a id="general"></a>

## 3. BE-02 và INT-01 · Chỉ chuyển GENERAL qua gRPC

**Thiết kế dự kiến** · [Server Python PY-01](../../apps/chatbot/README.md#py-01) đã nhận được yêu cầu từ client thử. Ở BE-02, Spring sẽ có client gRPC, quản lý channel, giới hạn đồng thời, deadline và cách xử lý lỗi. INT-01 sẽ nối cả luồng React → Spring → Python bằng `FakeProvider`. Mọi lượt vẫn đi qua T1, T2 và T3 của BE-01.

### 3.1. Câu hỏi nào thực sự đi sang Python?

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

[Điểm quyết định trong Java](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java) là `AiResponseRouter.route`. Cờ chọn Java hay Python chỉ có tác dụng sau khi router đi đến GENERAL. Đặt cờ Python không đảm bảo mọi câu hỏi đều tạo RPC. Với M1, nếu FAQ nhận ra “gỗ sồi”, câu trả lời có thể đến ngay từ Java.

Dù nguồn nào được chọn, kết quả hợp lệ đều trở về Spring để ghi T3. Khi thử GENERAL, hãy kiểm tra hai điều sau.

- [AiBusinessContextResolver](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java) hiện trả danh sách dữ kiện rỗng cho các nhánh. Để kiểm tra trường hợp có dữ kiện cần dùng fixture phù hợp.
- [HybridRagRetriever](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java) có thể gọi embedding trước khi kết luận không có tài liệu. `FakeProvider` chỉ giả lập phần sinh GENERAL ở Python. Muốn kiểm tra toàn luồng mà không gọi model thật, cần kiểm soát cả bước embedding và dữ liệu RAG ở Java.

### 3.2. Một lượt GENERAL thành công và một lượt quá hạn

```mermaid
sequenceDiagram
    participant S as Spring sau T2
    participant G as Client gRPC dự kiến
    participant P as ChatbotController
    participant F as FakeProvider
    participant D as Store DB
    S->>G: Router chọn GENERAL Python
    G->>P: GenerateReply với ID của M1, attempt 1
    Note over S,P: T2 đã trả connection
    P->>P: Xác thực bên gọi thử và kiểm tra dữ liệu
    P->>F: GeneralAnswerService.answer
    alt Kết quả đến trong hạn
        F-->>P: Nội dung và thông tin model
        P-->>G: Cùng ID, attempt, nguồn GENERAL
        G-->>S: Kết quả đã đối chiếu
        S->>D: T3 kiểm tra quyền và lease, ghi A1
        D-->>S: Commit COMPLETED
    else Hết deadline RPC
        G-->>S: Báo lỗi quá hạn
        S->>D: Đóng FAILED nếu còn quyền
        Note over S,D: Không gọi bù bằng Java, loại kết quả muộn
    end
    Note over S,D: M2 đợi M1 kết thúc
```

gRPC unary là một request và một response cho mỗi lần gọi thành công. HTTP gửi M1 có thể đã trả về từ T1. Nếu RPC sau đó lỗi, Spring xử lý trên **lượt AI**. Nó không thể đổi phản hồi HTTP của lần gửi M1 đã hoàn thành.

**Tại sao thử GENERAL trước?** Có thể kiểm tra định danh, lịch sử, timeout và cách lưu kết quả mà chưa phải chuyển FAQ, cache hoặc toàn bộ kho vector. Java vẫn cần xử lý các nhánh đứng trước GENERAL. Nếu muốn quay lui, cấu hình các lượt mới dùng GENERAL Java và đối soát lượt đang chạy. Tránh để hai service cùng sinh câu trả lời cho một lượt chưa rõ kết quả.

### 3.3. Từ object Java đến Protobuf rồi sang Python

[GeneralAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/general/GeneralAnswerGenerator.java) hiện nhận `GeneralPrompt` đã định dạng thành văn bản. Chuỗi prompt thiếu thông tin có cấu trúc như UUID từng tin và attempt. Adapter cần nhận các trường từ `AiReplyWork` trước khi định dạng prompt. [chatbot.proto](../../apps/contracts/proto/chatbot/v1/chatbot.proto) là nguồn đối chiếu kiểu dữ liệu.

Giả sử C1 mới tạo chỉ có hai tin USER. Khi M1 đã kết thúc, đến lượt xử lý M2.

| Trường | Khi nhận M1 | Khi nhận M2 |
| --- | --- | --- |
| `request_id` | UUID của M1 | UUID của M2 |
| `attempt` | 1 | 1 vì M2 là lượt mới |
| `conversation_id` | UUID của C1 | UUID của C1 |
| `assistant_code` | `general` | `general` |
| `question` | Gỗ sồi có đặc điểm gì? | Loại gỗ này có hợp làm bàn ăn không? |
| `history` | Rỗng, kể cả khi M2 đã lưu | Một phần tử gồm ID của M1, role USER và nội dung M1 |
| `routing_mode` | `GENERAL_ONLY` | `GENERAL_ONLY` nếu M2 cũng đến GENERAL Python |

Hai ID ở trên thuộc về **tin hỏi**. A1 có UUID riêng và không nằm trong lịch sử USER của M2 ở phiên bản này. Điều đó giúp giới hạn dữ liệu truyền nhưng có thể làm mất ngữ cảnh nếu người dùng hỏi “Ý thứ hai bạn vừa nói là gì?”. Đây là một giới hạn của chính sách lịch sử hiện tại.

```mermaid
flowchart TB
    A["Spring · AiReplyWork"] --> B["Adapter dự kiến<br/>Tách question và tối đa 19 tin USER trước"]
    B --> C["GenerateReplyRequest · Protobuf"]
    C --> D["Python · LocalCallerInterceptor"]
    D --> E["ChatbotController.GenerateReply"]
    E --> F["to_general_request · kiểm tra và chuyển kiểu"]
    F --> G["GeneralAnswerService.answer"]
    G --> H["FakeProvider.generate"]
    H --> I["to_response · gắn lại request_id và attempt"]
    I --> J["Spring dự kiến · kiểm tra response<br/>và ánh xạ sang kết quả Java"]
```

| Khi đọc Python | Liên hệ với Spring Boot |
| --- | --- |
| [main.py](../../apps/chatbot/src/demo_store_chatbot/main.py) và [running_server](../../apps/chatbot/src/demo_store_chatbot/rpc/server.py) | Gần với điểm khởi động và wiring bằng constructor. `main` tạo `FakeProvider`, truyền vào service rồi đăng ký controller. |
| [LocalCallerInterceptor](../../apps/chatbot/src/demo_store_chatbot/rpc/server.py) | Tương tự filter chạy trước controller. Metadata `x-demo-service` chỉ mô phỏng danh tính trên loopback. Xác thực giữa các service thật còn phải triển khai. |
| [ChatbotController.GenerateReply](../../apps/chatbot/src/demo_store_chatbot/rpc/chatbot_controller.py) | Nhận DTO sinh từ Protobuf, giới hạn thời gian, gọi service và chuyển lỗi sang status gRPC. |
| [to_general_request và to_response](../../apps/chatbot/src/demo_store_chatbot/rpc/mapping.py) | Tương tự validation và mapper. Từ chối ID sai, attempt dưới 1, mode khác `GENERAL_ONLY`, hơn 19 tin, tin trùng ID hoặc lặp ID câu hiện tại. Python giữ thứ tự Spring gửi. |
| [GeneralAnswerService.answer](../../apps/chatbot/src/demo_store_chatbot/general/service.py) và [FakeProvider](../../apps/chatbot/src/demo_store_chatbot/general/fake_provider.py) | Service gọi provider qua interface tương đương `Protocol`. `await` cho phép event loop xử lý RPC khác khi provider nhường quyền. Service từ chối nội dung rỗng. |

`FakeProvider` trong `main.py` trả cố định “Gỗ sồi có vân rõ.”. M2 có thể nhận đúng câu này dù hỏi khác. Bài thử chứng minh đường truyền và cách gắn kết quả với tin đích. Đánh giá chất lượng trả lời cần model và bộ câu hỏi phù hợp ở bước sau.

### 3.4. Ba giới hạn thời gian cần phân biệt

| Giới hạn | Thuộc về ai? | Khi hết hạn |
| --- | --- | --- |
| Lease của lượt | PostgreSQL và Spring, mặc định 120 giây | Kết quả mất quyền ghi. Bộ quét đóng lượt quá hạn. |
| Deadline của RPC | Client Spring ở BE-02, tính cho một lần gọi | Client ngừng chờ. Cần chừa thời gian để Spring ghi trạng thái trước khi lease hết hạn. |
| Ngân sách sinh câu trả lời | Controller PY-01 | Tối đa 10 giây ở bản thử. Nếu có deadline, lấy giá trị nhỏ hơn giữa 10 giây và thời gian còn lại trừ 50 ms để trả phản hồi. |

Khi nhận response, Spring cần so khớp `request_id` và `attempt`, kiểm tra nội dung, nguồn và quyền ghi hiện tại. Theo [hợp đồng v1](../../docs/contracts/chatbot-v1.md), `GENERAL` phía Python ánh xạ sang `AiAnswerSource.AI` của Java. Token vắng mặt khác token bằng 0. `LLM-01` mới bổ sung Gemini ở Python. `LLM-02` rà soát quota, hủy tác vụ và retry giữa các tầng.

<a id="full"></a>

## 4. Kiến trúc đích · Python điều phối toàn bộ nghiệp vụ AI

**Thiết kế cho các mốc sau INT-01** · Ở `GENERAL_ONLY`, Java đã chọn nguồn xong mới gọi Python. Ở `FULL`, Spring gửi ngay ngữ cảnh đã được phép sau T2 để Python tự chọn nguồn. [Protobuf](../../apps/contracts/proto/chatbot/v1/chatbot.proto) đã khai báo giá trị `FULL`, nhưng [mapper Python hiện tại](../../apps/chatbot/src/demo_store_chatbot/rpc/mapping.py) vẫn từ chối giá trị này. Tên mode trong schema chưa chứng minh tính năng đã hoạt động.

### 4.1. Ai sở hữu dữ liệu và quyết định nào?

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

**Spring** xác định ai được hỏi, tin nào là tin đích, dữ liệu nào được phép gửi, lượt nào còn quyền ghi và câu trả lời thuộc hội thoại nào. Nó vẫn lưu M1, M2, A1, A2 và điều phối worker như BE-01.

**Python** chọn FAQ → cache → BUSINESS → RAG → GENERAL, dựng prompt khi cần, gọi model và ghi usage chi tiết. Khi FAQ hay cache công khai đã trả lời được, Python có thể kết thúc mà không gọi embedding hay LLM. Câu hỏi phụ thuộc vào lịch sử hoặc dữ liệu cá nhân không phù hợp với cache chung.

**Dữ liệu** được chia theo quyền sở hữu. Store DB và AI DB trên hình là hai phạm vi dữ liệu logic. `DATA-01` sẽ chốt database hay schema riêng và tài khoản của từng service. Sau chuyển giao, Python không cần quyền đọc trực tiếp bảng đơn hàng. Spring giữ kết quả theo lượt, còn báo cáo chi phí cần tránh cộng lại usage của cùng một lần gọi ở hai bên.

### 4.2. Một lượt chat FULL, gồm cả trường hợp cần dữ kiện cửa hàng

```mermaid
sequenceDiagram
    participant S as Spring
    participant P as Python
    participant D as AI DB
    participant L as Provider
    Note over S: T1 và T2 đã commit
    S->>P: FULL, request_id và attempt
    P->>D: Tra FAQ, rồi cache nếu cần
    D-->>P: Kết quả tra cứu
    alt Đã có câu trả lời
        P-->>S: FAQ hoặc CACHE
    else Cần xử lý tiếp
        opt Câu hỏi cần dữ kiện đơn hàng
            P->>S: GetOrderContext theo lượt
            S->>S: Kiểm tra chủ sở hữu và quyền
            S-->>P: Dữ kiện đã lọc hoặc từ chối
        end
        alt Yêu cầu cá nhân thiếu quyền hoặc dữ kiện
            P-->>S: Hướng dẫn an toàn
        else Có thể tiếp tục
            opt Cần truy xuất RAG
                P->>L: Embedding câu hỏi
                L-->>P: Vector
                P->>D: Tìm đoạn liên quan và đang hoạt động
                D-->>P: Ngữ cảnh cho phép
            end
            P->>L: Sinh theo BUSINESS, RAG hoặc GENERAL
            L-->>P: Nội dung và usage nếu có
            P-->>S: Phản hồi cùng ID và attempt
        end
    end
    Note over S: T3 kiểm tra lại và lưu tối đa một tin AI
```

**Ví dụ M1 và M2.** M1 có thể được Python trả lời từ tài liệu về gỗ sồi. M2 vẫn phải chờ M1 kết thúc trong C1. Spring đưa M1 vào lịch sử để Python có cơ sở hiểu “loại gỗ này”. Nếu hội thoại không có tài liệu phù hợp, router mới xét GENERAL theo chính sách. Bình ở C2 không nhận lịch sử của An.

**Ví dụ BUSINESS.** Nếu An hỏi “Đơn hàng của tôi đã giao chưa?”, Python cần dữ kiện của đơn hàng. RPC phụ `GetOrderContext` dự kiến cho phép Spring tra người gửi từ lượt đang hoạt động, xác minh quyền sở hữu rồi chỉ trả các trường cần thiết. Không dùng ID do model suy đoán làm căn cứ cấp quyền. Khi thiếu dữ kiện, câu trả lời phải hướng dẫn người dùng tra cứu an toàn.

**Rủi ro nâng cao** · Trong lúc Spring đợi `GenerateReply`, nó còn có thể phải phục vụ `GetOrderContext`. Nếu mọi thread trong một pool đều đang chờ Python và RPC phụ cũng đòi đúng pool đó, hai phía có thể chờ nhau tới hết deadline. Thiết kế cần dành năng lực xử lý riêng cho RPC phụ, truyền thời gian còn lại và kết thúc transaction trước khi chờ mạng. Hợp đồng này vẫn là đề xuất ở [BIZ-01](tasks.md).

### 4.3. Vì sao chat dùng gRPC còn nhập tài liệu dùng RabbitMQ?

Với một lượt chat, worker Spring cần nhận câu trả lời trong thời hạn của lượt để quyết định có ghi A1. Với một tệp 500 trang, admin cần mã job để rời trang rồi quay lại xem tiến độ. Worker Python nhập tài liệu nên chạy ở tiến trình riêng để việc trích xuất nặng không chiếm event loop phục vụ chat.

```mermaid
sequenceDiagram
    participant U as Admin
    participant S as Spring
    participant Q as RabbitMQ
    participant W as Worker Python
    participant D as AI DB
    U->>S: Tải tài liệu lên
    S->>S: Kiểm tra quyền, lưu tệp, commit job và outbox
    S-->>U: HTTP 202 và job_id
    S->>Q: Phát ImportDocument từ outbox
    Q->>W: Giao job_id, object_key và checksum
    W->>W: Đọc tệp, chia đoạn, embedding theo lô
    W->>D: Ghi phiên bản đang chuẩn bị
    alt Đã kiểm tra đủ dữ liệu
        W->>D: Kích hoạt phiên bản và ghi outbox kết quả
        W->>Q: Phát DocumentImported
    else Xử lý thất bại
        W->>D: Giữ bản cũ, ghi lỗi và outbox
        W->>Q: Phát DocumentImportFailed
    end
    Q->>S: Chuyển sự kiện theo job_id
    S->>S: Đối chiếu và cập nhật trạng thái job
    U->>S: Xem lại tiến độ
    S-->>U: Trạng thái đã lưu
```

**Outbox** là bản ghi thông điệp cần phát, được lưu cùng transaction với thay đổi nghiệp vụ. Nếu service dừng sau commit nhưng trước khi gửi RabbitMQ, tiến trình phát có thể đọc lại outbox. Broker có thể giao lại, vì vậy consumer vẫn phải kiểm tra ID và trạng thái. `object_key` trỏ đến tệp dùng chung để tránh chuyển cả tệp qua queue.

Ba cơ chế dùng cho ba công việc khác nhau trong Demo Store.

| Cơ chế | Dữ liệu đi qua | Ai cần kết quả? |
| --- | --- | --- |
| `ai_reply_requests` của BE-01 | Trạng thái lượt chat, liên kết câu hỏi và câu trả lời | Worker Spring cần tìm lượt tới hạn xử lý đúng thứ tự. |
| RabbitMQ tùy cấu hình realtime | Sự kiện tin đã tạo, phục vụ dispatcher | Trình duyệt cần cập nhật tin và danh sách hội thoại qua STOMP. |
| RabbitMQ cho tài liệu ở MQ-01 đến MQ-03 | Lệnh `ImportDocument` và sự kiện tiến độ, kết quả | Admin theo dõi `job_id`. Python chịu trách nhiệm chuẩn bị chỉ mục. |

Sơ đồ trên mô tả luồng nhập **dự kiến**. [RagImportService hiện tại](../../apps/api/src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java) vẫn nằm ở Java. Việc chuyển từng phần giúp so sánh chất lượng truy xuất, nhưng cần thêm kho dùng chung, quyền truy cập, đối soát dữ liệu, xử lý giao lại và kế hoạch quay lui.

<a id="ownership"></a>

## 5. Bảng tra cứu · Class nào ở lại Spring, phần nào chuyển sang Python?

Các tên dưới đây là tên trong source Java. Cột cuối mô tả trách nhiệm dự kiến khi chuyển xong. Python có thể tổ chức module khác Java.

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

### Cách chuyển dần và quay lui

1. **BE-02 và INT-01** · Dùng `GENERAL_ONLY` với fake. Đối chiếu ID, attempt, lịch sử, lỗi mạng, số tin đã lưu và sự kiện sau commit. Kiểm tra cả widget lẫn trang chat.
2. **LLM-01 và LLM-02** · Chuyển prompt GENERAL và provider thật sang Python. Theo dõi số lần gọi, hủy tác vụ, giá và số token. Mất phản hồi có thể xảy ra sau khi provider đã chấp nhận yêu cầu.
3. **DATA-01, PY-02, PY-03, BIZ-01 và RAG** · Thử chuyển dữ liệu trên bản sao. Kiểm tra quyền, FAQ, cache, dữ kiện, độ liên quan của tài liệu và chiều vector. Mỗi tập dữ liệu có một bên chịu trách nhiệm ghi tại từng mốc.
4. **INT-02** · Mở `FULL` cho một nhóm hội thoại. Gắn lựa chọn xử lý với từng request. So sánh bằng cùng bộ câu hỏi trước và sau chuyển đổi. Khi cần quay lui, ngừng cấp việc mới cho đường vừa bật, xử lý hoặc vô hiệu hóa lượt còn chạy, đối soát dữ liệu rồi đổi hướng cho lượt tiếp theo.
5. **MQ, STREAM, OPS và CLEAN** · Di chuyển nhập tài liệu theo job riêng. Streaming là bước tiếp theo của unary. Chỉ lưu câu trả lời hoàn chỉnh. Giữ đường Java cũ cho đến khi đã diễn tập quay lui và kiểm tra vận hành.

<a id="review"></a>

## 6. Tự ôn lại bằng một lượt chat

Thử che cột bên phải và giải thích bằng lời của bạn.

| Câu hỏi | Cách kiểm tra câu trả lời |
| --- | --- |
| Đọc hết `MessageCreatedRealtimeDispatcher.publish()` rồi, đi đâu để gặp AI? | Quay về lời gọi `aiReplyRequestMapper.enqueue(...)` trong `MessageService.sendMessage`. Sau đó mở `AiReplyWorker.start` và `AiChatService.processNext`. Dispatcher không gọi AI. |
| Vì sao M2 đã hiện trên giao diện mà AI chưa xử lý M2? | T1 của M2 đã xong. Điều kiện tiền nhiệm trong `claimNext` vẫn thấy M1 chưa ở trạng thái cuối. |
| Vì sao không bỏ hết khóa để tăng tốc? | Khóa ngắn vẫn bảo vệ thứ tự cấp lượt và việc giành quyền hoàn tất. Phần cần tách ra là thời gian chờ model. |
| Nếu A1 đã lưu nhưng trình duyệt chưa thấy thì kiểm tra gì? | Đối chiếu `assistant_message_id` và API lịch sử, sau đó kiểm tra listener sau commit, cấu hình RabbitMQ, destination STOMP và subscription React. Không tự gọi lại model chỉ vì UI thiếu tin. |
| Một dòng `COMPLETED` có chứng minh provider chỉ tính phí một lần không? | Nó xác nhận một kết quả đã lưu. Muốn đếm cuộc gọi và chi phí, cần đối chiếu usage, retry và log đã lọc của provider. |
| Khi nào Python chạy router? | Với `GENERAL_ONLY`, router Java đã ra quyết định. Với `FULL`, Python dự kiến nhận cả nhiệm vụ chọn nguồn. Spring vẫn kiểm soát quyền lưu câu trả lời. |

**Cách nhớ** · BE-01 đổi **cách giao việc**. BE-02 và INT-01 thử đổi **nơi sinh GENERAL**. FULL đổi **nơi quyết định câu trả lời**. Quyền ghi tin vào hội thoại luôn ở Spring.

Đọc tiếp [BE-01 và hướng dẫn kiểm chứng](be-01.md) · [Roadmap](tasks.md) · [Tiêu chí AC1–AC9](requirements.md) · [Hợp đồng gRPC và RabbitMQ](../../docs/contracts/chatbot-v1.md) · [Thực hành Python](learning.md).
