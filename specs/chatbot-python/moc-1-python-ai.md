# Mốc 1 · Thiết kế Python AI Microservice xử lý FULL

**Trạng thái · Đã triển khai bản demo Python độc lập.** Client gửi `GenerateReply(FULL)`. Router xử lý đủ năm nguồn cho cửa hàng sơn. [Chạy thử](../../apps/chatbot/README.md#py-01) bằng PostgreSQL riêng và API Ollama mô phỏng. Chưa tích hợp Spring hoặc đo chất lượng model thật.

[Đối chiếu mã nguồn](#hien-trang) · [Cấu trúc module](#modules) · [Dữ liệu RPC](#du-lieu-rpc) · [Luồng FULL](#luong-full) · [Dữ liệu AI](#du-lieu-ai) · [Thời hạn và lỗi](#van-hanh) · [Nghiệm thu](#kiem-thu) · [Quyết định đã chốt](#quyet-dinh)

## Phạm vi và căn cứ

- **Đã thống nhất** theo [ADR 0001](../../docs/decisions/0001-grpc-chat.md) và [yêu cầu](requirements.md). Với `FULL`, Python chịu trách nhiệm phân loại, định tuyến FAQ → CACHE → BUSINESS → RAG → GENERAL, lấy ngữ cảnh, dựng prompt, gọi provider, ghi cache và theo dõi từng lần gọi model. Mỗi lượt chỉ có một router.
- **Dữ liệu thử** gồm FAQ giao hàng, cache kiến thức sơn, tài liệu bảo hành và hướng dẫn thi công. [Fixture](../../apps/chatbot/examples/seed_demo.py) dùng vector cố định. [Kiểm tra Gemini](../../apps/chatbot/tests/test_full.py) dùng mock SDK.
- **Ranh giới với Spring** theo [BE-01](architecture-evolution.md#be01). Spring sở hữu quyền, dữ liệu Store, lịch sử, thứ tự, lease, ghi tin và realtime. [Mốc 2](tasks.md#moc-2) mới nối `ChatbotGrpcClient` sau transaction nhận việc. [Mốc 3](tasks.md#moc-3) chuyển dữ liệu AI thật và luồng [nhập tài liệu](../../apps/api/src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java#L50). Mốc 2 bổ sung gRPC ngược để xác minh đơn. Streaming và job RabbitMQ là phần mở rộng riêng.
- **Cách đọc.** [Mục 8](#quyet-dinh) ghi các quyết định và thông số khởi đầu. [Hợp đồng v1](../../docs/contracts/chatbot-v1.md#generate-reply) quy định dữ liệu qua mạng.

<a id="hien-trang"></a>

## 1. Đối chiếu với mã đang chạy

### Nghiệp vụ Java cần tiếp nhận

| Điểm đọc trong Java | Hành vi hiện tại | Hệ quả cho Python |
| --- | --- | --- |
| [AiChatService.processNext](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java#L22) và [AiResponseRouter.route](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java#L63) | Dòng 34 gọi router Java sau khi nhận việc. Router dừng ở nguồn đầu tiên phù hợp. | `ChatService` nhận trọn lượt. `AiRouter` chọn nguồn cho cả năm nhánh. |
| [FaqMatcherService.match](../../apps/api/src/main/java/com/quochuy/ai/faq/FaqMatcherService.java#L24) và [findAllEnabled](../../apps/api/src/main/resources/mapper/FaqEntryMapper.xml#L18) | Mỗi lần gọi đều đọc tất cả FAQ bật theo thời điểm tạo, tách mẫu và kiểm tra chuỗi con. | Nạp mẫu theo trợ lý, chuẩn hóa một lần, ưu tiên khớp chính xác. |
| [TextNormalizer](../../apps/api/src/main/java/com/quochuy/utils/TextNormalizer.java#L15) và [AiQuestionClassifier](../../apps/api/src/main/java/com/quochuy/ai/business/AiQuestionClassifier.java#L39) | Bộ chuẩn hóa FAQ/cache có thể loại chữ `đ`, bộ phân loại đổi `đ` thành `d`. | Dùng chung quy tắc chuẩn hóa cho câu hỏi, mẫu, từ khóa, khóa cache và bộ lọc thông tin cá nhân. |
| [AiAnswerCacheService](../../apps/api/src/main/java/com/quochuy/ai/cache/service/AiAnswerCacheService.java#L29), [SQL đọc cache](../../apps/api/src/main/resources/mapper/AiAnswerCacheMapper.xml#L20) và [transaction ghi](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java#L94) | Ghi hạn dùng rỗng. Khóa chỉ gồm trợ lý và câu chuẩn hóa. [Router đánh dấu RAG có thể cache](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java#L138) nhưng transaction chỉ ghi nguồn `AI` đủ điều kiện. | Thống nhất chính sách đọc và ghi trong `CachePolicy`. Bắt đầu với GENERAL công khai có hạn dùng và phiên bản. |
| [AiQuestionClassifier.classify](../../apps/api/src/main/java/com/quochuy/ai/business/AiQuestionClassifier.java#L21), [từ khóa](../../apps/api/src/main/resources/application-questions.yml#L1) và [AiBusinessContextResolver](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java#L27) | Có phân loại nhưng cả bốn nhánh đều trả danh sách dữ kiện rỗng. | Dùng dữ kiện giả có kiểm tra quyền, thử riêng ca thiếu dữ kiện và sai chủ. |
| [Quy tắc nhóm](../../apps/api/src/main/java/com/quochuy/ai/rag/ingestion/RuleBasedRagAssistantCodeResolver.java#L13), [HybridRagRetriever](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java#L97) và [SQL vector, full-text](../../apps/api/src/main/resources/mapper/RagChunkMapper.xml#L15) | SQL trả điểm thực. Bước gộp đổi sang điểm thứ hạng nên kết quả vector đầu có thể vượt ngưỡng dù ít liên quan. | Tách [kiểm tra mức liên quan và xếp hạng](#rag). Kiểm tra câu ngoài phạm vi trên chỉ mục có dữ liệu. |
| [DefaultAiPromptBuilder](../../apps/api/src/main/java/com/quochuy/ai/prompt/DefaultAiPromptBuilder.java#L82), [ba generator dùng ChatModel](../../apps/api/src/main/java/com/quochuy/ai/config/AiConfig.java#L26) và [GeneralLlmAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/general/GeneralLlmAnswerGenerator.java#L20) | BUSINESS/RAG tách riêng câu hỏi cuối, GENERAL dùng toàn bộ lịch sử Java. Generator gán tên model cố định và bỏ trống token. | Một cách ghép lịch sử và câu hỏi cho cả ba template. Đọc model và số đo từ lần gọi thực tế. |

### Thay đổi từ PY-01 đến FULL

| File | Hành vi của bản FULL |
| --- | --- |
| [main.py](../../apps/chatbot/src/demo_store_chatbot/main.py) và [server.py](../../apps/chatbot/src/demo_store_chatbot/rpc/server.py) | Tạo pool, chọn provider, nạp FAQ, chạy gRPC trên loopback và đóng tài nguyên khi dừng. |
| [rpc/mapping.py](../../apps/chatbot/src/demo_store_chatbot/rpc/mapping.py) | Chỉ nhận `FULL`. Giữ UUID, vai trò, câu hỏi riêng và số đo từng lần gọi model. |
| [Controller](../../apps/chatbot/src/demo_store_chatbot/rpc/chatbot_controller.py) | Deadline chung, hủy, quá tải, ánh xạ lỗi và đo độ trễ. |
| [OllamaMock](../../apps/chatbot/src/demo_store_chatbot/providers/ollama_mock.py) và [GeminiProvider](../../apps/chatbot/src/demo_store_chatbot/providers/gemini.py) | Cùng giao diện. Ollama giả lập HTTP ngay trong tiến trình, có bộ đếm và độ trễ tùy chọn. |
| [Client](../../apps/chatbot/examples/py01_client.py) và [bộ câu hỏi](../../apps/chatbot/examples/check_full.py) | Dùng FULL cho mọi nguồn, hỗ trợ danh sách usage rỗng. Bài kiểm tra Protobuf qua file của RPC-01 giữ enum cũ. |

<a id="modules"></a>

## 2. Cấu trúc trong apps/chatbot

Cây dưới đây nhóm các file cùng thư mục trên một dòng. `generated/` vẫn được sinh từ schema chung. `rest/` chỉ phục vụ [ví dụ HTTP](../../apps/chatbot/README.md#rest-example).

```text
apps/chatbot/
├── pyproject.toml, uv.lock, README.md, alembic.ini
├── migrations/versions/
├── examples/         py01_client.py, check_full.py, seed_demo.py
├── src/demo_store_chatbot/
│   ├── main.py, config.py
│   ├── generated/chatbot/v1/
│   ├── rpc/          server.py, chatbot_controller.py, mapping.py
│   ├── chat/         models.py, service.py, router.py
│   ├── faq/          matcher.py
│   ├── cache/        policy.py
│   ├── business/     classifier.py, service.py
│   ├── rag/          retriever.py
│   ├── prompt/       builder.py
│   ├── providers/    base.py, gemini.py, ollama_mock.py
│   ├── usage/        recorder.py
│   ├── database/     connection.py, store.py
│   ├── shared/       text_normalizer.py
│   ├── general/      tương thích kiểm thử PY-01
│   └── rest/
└── tests/            test_full.py, test_pg_full.py, run_isolated.py và các test giao thức
```

| Module và thành phần | Trách nhiệm và giới hạn |
| --- | --- |
| `main.py`, `config.py`, `general/errors.py` | Đọc và kiểm tra cấu hình khi khởi động. Tạo pool, client, repository và service một lần rồi truyền qua constructor. Định nghĩa lỗi nghiệp vụ độc lập với mã gRPC. |
| `rpc/ChatbotController` và mapper | Kiểm tra giao tiếp, chuyển Protobuf ↔ DTO, tính ngân sách thời gian, truyền hủy và chuyển lỗi. Chỉ tầng này cần biết message Protobuf. |
| `chat/ChatService` | Điều phối một lượt. Tạo bộ ghi usage riêng, nhận quyết định từ router, gọi builder và provider nếu cần, kiểm tra nội dung, áp dụng chính sách ghi cache và trả `ChatReply`. |
| `chat/AiRouter` | Duyệt nguồn theo ưu tiên. Gọi matcher, cache, BUSINESS và retriever. Trả một `RouteDecision`. GENERAL là quyết định cuối với template riêng. |
| `shared/text_normalizer.py` và `faq/FaqMatcher` | Chuẩn hóa văn bản phục vụ so khớp. Nạp và tìm mẫu công khai từ `AiStore.faqs`. |
| `cache/policy.py` | Xét điều kiện trước khi đọc và trước khi ghi. `AiStore` lưu giá trị, hạn dùng và số lần trúng. |
| `business/classifier.py`, `BusinessService`, `BusinessContextProvider` | Xác định ý định, lấy phần dữ kiện được phép dùng, phân biệt câu ngoài nghiệp vụ với trường hợp phải dừng an toàn. Dùng `FakeBusinessContextProvider` trong thử nghiệm. |
| `resolve_group`, `HybridRetriever`, `rank` | Chọn nhóm, gọi embedding, dùng `AiStore` lấy hai danh sách ứng viên, lọc và gộp thành các đoạn có bằng chứng liên quan. |
| `prompt/builder.py` | Chọn template BUSINESS, RAG hoặc GENERAL. Kiểm soát lượng lịch sử, dữ kiện và đoạn tài liệu. Truyền câu hỏi công khai đúng một lần. Với đơn hàng, chỉ dùng trạng thái đã lọc. |
| `providers/LlmProvider` và `EmbeddingProvider` | Hai giao diện bất đồng bộ cho sinh văn bản và tạo vector. `GeminiProvider` và `OllamaMock` trả kết quả kèm metadata. Cách dùng SDK chỉ nằm trong adapter. |
| `usage/UsageRecorder` và `AiStore` | Ghi trạng thái và thời gian từng thao tác theo lượt. Dùng cùng dữ liệu để dựng `usage[]` và đối soát lỗi. |
| `database/connection.py` và `AiStore` | Quản lý pool dùng chung, cấp connection theo thao tác và đóng khi dừng. `AiStore` chỉ truy cập các bảng AI có liên quan. |

**Một đường truy cập DB.** [SQLAlchemy Core Async](../../apps/chatbot/src/demo_store_chatbot/database/store.py) quản lý truy vấn, transaction và pool. psycopg 3 là driver thực thi. [Alembic](../../apps/chatbot/migrations/versions/0001_full.py) chỉ thay đổi cấu trúc bảng bằng tài khoản migration. Xem [dependency](../../apps/chatbot/pyproject.toml).

### Cấu hình và khởi động

[Settings](../../apps/chatbot/src/demo_store_chatbot/config.py) đọc biến môi trường có tiền tố `CHATBOT_`. Kiểm tra quyền, phiên bản migration và số chiều trước khi phục vụ. Dùng SelectorEventLoop trên Windows.

| Nhóm | Giá trị cần có và cách kiểm tra |
| --- | --- |
| gRPC và giới hạn tải | Địa chỉ loopback cho thử nghiệm, cổng, giới hạn RPC đồng thời, thời hạn xử lý, phần thời gian dự phòng và thời gian chờ khi dừng. Phần dự phòng phải nhỏ hơn thời hạn. |
| PostgreSQL | Chuỗi kết nối, schema, kích thước pool và thời gian chờ. Xác minh đúng schema thử, phiên bản migration và quyền trước khi nạp FAQ. |
| Provider | Chế độ giả hoặc Gemini, model sinh câu, giới hạn đầu ra, temperature và số lần gọi đồng thời. Chế độ giả hoạt động khi thiếu khóa thật. Chế độ Gemini báo lỗi cấu hình nếu thiếu thông tin cần thiết. |
| Embedding và RAG | Model, phiên bản, số chiều phải khớp chỉ mục đang dùng. K dương, có ngưỡng từng kênh, trọng số không âm và tổng bằng 1. |
| FAQ, cache và log | Chu kỳ làm mới, hạn dùng cache, phiên bản chính sách và mức log. Kiểm tra thời gian dương. Log chỉ chứa các trường được phép, kể cả khi khởi động thất bại. |

Khi khởi động thất bại, đóng tài nguyên đã mở và báo loại lỗi. Không in giá trị bí mật hoặc tự đổi sang provider thật.

<a id="du-lieu-rpc"></a>

## 3. Dữ liệu từ AiReplyWork đến ChatReply

Ở mốc 1, client thử tạo dữ liệu tương đương một lượt đã được Spring kiểm tra. Ở mốc 2, [AiReplyTransactions.claimNext](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java#L54) trả [AiReplyWork](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java#L9) sau khi kiểm tra tin đích. Client Java chỉ ánh xạ các trường trong [GenerateReplyRequest](../../apps/contracts/proto/chatbot/v1/chatbot.proto#L48). Giữ nguyên số hiệu trường, `GENERAL_ONLY = 1` và `FULL = 2` trong schema. Đường tích hợp chỉ gửi `FULL`.

| Dữ liệu nguồn | Trường RPC và DTO Python | Quy tắc |
| --- | --- | --- |
| [AiReplyClaim](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyClaim.java#L6) | `request_id`, `attempt`, `conversation_id` | Dùng UUID tin USER đã lưu và UUID hội thoại. `attempt` bắt đầu từ 1. Không dùng `clientMessageId`. |
| `work.conversation()` | `assistant_code` | Mã trợ lý có nội dung. Không dùng mã này thay cho nhóm tài liệu. |
| `work.question()` | `question` | Nội dung tin đích sau khi lọc, không được rỗng sau khi cắt khoảng trắng hai đầu. |
| `work.messages()` trừ tin cuối | `history` gồm các `ChatMessage` | Giữ `message_id`, `role=USER` và `content` không rỗng sau khi cắt khoảng trắng hai đầu. Tối đa 19 tin trước câu hỏi, cũ đến mới. UUID khác nhau và khác `request_id`. Hai tin khác ID được phép trùng câu chữ. |
| Chế độ do client đặt | `routing_mode` | Kiểm tra `FULL` trước khi gọi `ChatService`. Mode thiếu hoặc không hỗ trợ trả `INVALID_ARGUMENT`. |

[SQL lịch sử](../../apps/api/src/main/resources/mapper/MessageMapper.xml#L105) lấy tối đa 20 tin USER đến hết lượt đích. Nếu tin thứ ba đến khi đang xử lý tin thứ hai, request của tin thứ hai chỉ có tin thứ nhất trong `history`. Python giữ nguyên thứ tự nhận được. Schema v1 không gửi `turn_no` nên việc sắp thứ tự và kiểm tra thành viên thuộc Spring.

**DTO nội bộ** nên dùng dữ liệu bất biến theo lượt. `ChatRequest` giữ các trường đã kiểm tra. `RouteDecision` có đúng một trong hai dạng sau.

| Dạng | Nguồn và dữ liệu | Xử lý tiếp |
| --- | --- | --- |
| Đã có câu trả lời | FAQ, CACHE hoặc BUSINESS với hướng dẫn an toàn | Kiểm tra nội dung rồi trả trực tiếp. |
| Cần sinh câu | BUSINESS với dữ kiện, RAG với các đoạn đã chọn hoặc GENERAL với ngữ cảnh đã lọc | `build_prompt` chọn template, `ChatService` gọi `LlmProvider` một lần. |

Mapper chuyển `ChatReply` thành [GenerateReplyResponse](../../apps/contracts/proto/chatbot/v1/chatbot.proto#L69) với `request_id` và `attempt` khớp yêu cầu, nội dung khác rỗng sau khi cắt khoảng trắng hai đầu, một `source` hợp lệ, `latency_ms` toàn lượt tại Python và `usage[]` theo thứ tự gọi. Giữ nguyên `GENERAL` trên mạng. Việc đổi thành `AiAnswerSource.AI` nếu còn cần thuộc adapter Java ở mốc 2. [AiRoutedResponse hiện tại](../../apps/api/src/main/java/com/quochuy/ai/chat/dto/AiRoutedResponse.java#L9) chỉ giữ một bộ số đo nên Java cần kiểm tra cả danh sách trước khi chuyển DTO.

<a id="luong-full"></a>

## 4. Luồng xử lý FULL

1. **Nhận RPC.** Interceptor kiểm tra danh tính service. Controller kiểm tra request, thời gian còn lại và giới hạn tải. Mapper tạo `ChatRequest`. `ChatService` tạo bộ ghi usage riêng cho RPC này.
2. **Xét phạm vi dữ liệu.** Giữ câu gốc cho model. Với bản dùng để so khớp, chuyển chữ thường, tách dấu Unicode, bỏ dấu, đổi `đ` thành `d`, thay dấu câu bằng khoảng trắng và gộp khoảng trắng. Cả “ĐƠN HÀNG” và “don hang” cho cùng khóa `don hang`. Xét cả bản gốc khi nhận diện mã đơn, email hay số điện thoại. Dùng quy tắc cục bộ để đánh dấu câu riêng tư hoặc phụ thuộc lịch sử trước khi cho phép dùng nguồn công khai.
3. **Chọn nguồn.** `AiRouter` xét lần lượt các nguồn đủ điều kiện theo bảng dưới đây. Dừng ngay khi có quyết định. Không gọi trước embedding hoặc LLM trong lúc chờ FAQ và cache.
4. **Hoàn tất câu trả lời.** `ChatService` xử lý một trong hai dạng quyết định. Đối với đơn hàng chỉ gửi trạng thái đã lọc và một yêu cầu tóm tắt cố định cho provider. Khi dựng prompt, tách chỉ dẫn hệ thống khỏi nội dung người dùng và tài liệu. Giữ câu hỏi hiện tại, ưu tiên các đoạn liên quan và cắt lịch sử từ tin cũ nhất nếu vượt ngân sách. Không thêm dữ kiện chưa được cấp phép.
5. **Kết thúc lượt.** Kiểm tra nội dung, hoàn tất số đo từng thao tác, xét ghi cache và trả phản hồi trong thời gian còn lại. Nếu đã hủy hoặc quá hạn, dừng các bước tiếp theo. Ghi nhận thao tác model đã gửi để đối soát.

| Thứ tự | Điều kiện chọn | Khi không đáp ứng |
| --- | --- | --- |
| 1 · FAQ | Câu hỏi phù hợp với một mẫu công khai đang bật của trợ lý. | Xét CACHE. |
| 2 · CACHE | Câu được phép dùng chung và bản ghi đúng trợ lý, khóa, phiên bản, còn hạn. | Xét BUSINESS. |
| 3 · BUSINESS | Có dữ kiện được phép dùng hoặc cần trả hướng dẫn an toàn vì thiếu dữ kiện hay quyền. | Chỉ đi tiếp khi câu hỏi không cần dữ kiện nghiệp vụ riêng. |
| 4 · RAG | Truy xuất thành công và có ít nhất một đoạn đủ liên quan, đúng phạm vi. | Khi truy xuất thành công nhưng thiếu bằng chứng, xét GENERAL. Lỗi hạ tầng đi theo [quy tắc lỗi](#van-hanh). |
| 5 · GENERAL | Các nguồn trước không giải quyết được câu hỏi và câu được phép gửi cho model. | Thiếu thông tin riêng của cửa hàng thì nêu rõ giới hạn, tránh suy đoán. |

### FAQ và cache dùng chung

- **FAQ.** Tách mẫu theo ký tự `|` khi nạp dữ liệu, bỏ mẫu rỗng. Tra trong bộ nhớ theo trợ lý. Ưu tiên khớp toàn câu, sau đó khớp cụm từ theo ranh giới từ, độ ưu tiên đã cấu hình và ID ổn định khi hòa. Làm mới bằng cách thay cả bộ mẫu đã kiểm tra. Khi refresh lỗi, chỉ dùng mẫu cũ tối đa hai chu kỳ từ lần nạp thành công. Nếu FAQ và cache đều khớp thì FAQ thắng.
- **CACHE.** Chỉ ghi câu GENERAL công khai, không dùng lịch sử, không chứa dữ liệu cá nhân trong cả câu hỏi lẫn câu trả lời. Mặc định bỏ qua đọc/ghi nếu không chứng minh được tính độc lập với người dùng và ngữ cảnh. Ví dụ “Cái đó giá bao nhiêu?” không được dùng chung. Tăng số lần trúng khi đọc. Chưa ghi cache RAG vì tài liệu có thể đổi. Tăng phiên bản cache khi thay đổi quy tắc chuẩn hóa, tri thức hoặc chính sách sinh câu có thể làm câu trả lời cũ mất hiệu lực.

<a id="business"></a>

### BUSINESS và quyền

[classify](../../apps/chatbot/src/demo_store_chatbot/business/classifier.py) phân biệt `PUBLIC`, `ORDER`, `PRIVATE` và `LIVE_PRODUCT` bằng quy tắc cục bộ. “Chính sách giao hàng của shop?” khớp FAQ và trả trực tiếp. “Đơn ORDER-001 đã thanh toán chưa?” cần xác minh quyền. “Sơn mã X còn hàng không?” cần dữ liệu mới, bản thử hướng dẫn liên hệ shop. Quy tắc chỉ chọn cách xử lý. Python luôn kiểm soát thao tác lấy dữ liệu. Bộ quy tắc demo chưa đủ để tiếp nhận dữ liệu thật.

V1 không có `user_id` hay bằng chứng sở hữu đơn. Trong môi trường thử, bộ kiểm thử đăng ký trước quan hệ giữa `(request_id, attempt, conversation_id)`, người hỏi giả và quyền trên dữ kiện giả. `FakeBusinessContextProvider` chỉ trả các trường đã lọc theo quan hệ đó. UUID dùng để tìm kịch bản. Không cấp quyền từ UUID, nội dung chat, metadata tự khai hay kết quả LLM.

| Kết quả lấy dữ kiện | Quyết định |
| --- | --- |
| Có dữ kiện đã kiểm tra cho câu hỏi | BUSINESS với dữ kiện tối thiểu. Model chỉ diễn đạt thông tin được cấp. |
| Yêu cầu cần dữ kiện riêng nhưng thiếu fixture, thiếu quyền, sai chủ hoặc không có dữ kiện | BUSINESS với cùng hướng dẫn an toàn, không tiết lộ sự tồn tại của đơn. Dừng trước RAG, LLM và cache chung. |
| Câu hỏi kiến thức công khai, không cần dữ kiện nghiệp vụ riêng | Tiếp tục RAG. |

Lỗi danh tính **service** bị chặn ở interceptor trước khi vào BUSINESS. Ở mốc 2 khi bổ sung [GetOrderContext](../../docs/contracts/chatbot-v1.md#L89), Spring tra người gửi và quyền từ lượt hợp lệ. Python chỉ thay implementation của `BusinessContextProvider`, không đọc bảng Store.

<a id="rag"></a>

### RAG và điều kiện chuyển GENERAL

1. `resolve_group` xác định `POLICY`, `USER_GUIDE`, `FAQ` hoặc `COMMON`. Ưu tiên câu hiện tại. Với câu phụ thuộc ngữ cảnh, có thể xét tối đa sáu tin trước làm điểm xuất phát theo [quy tắc Java](../../apps/api/src/main/java/com/quochuy/ai/rag/ingestion/RuleBasedRagAssistantCodeResolver.java#L37). Nhóm tài liệu `FAQ` phục vụ truy xuất tài liệu, khác nhánh FAQ có đáp án sẵn.
2. `HybridRetriever` bỏ qua embedding nếu nhóm không có tài liệu đang hoạt động. Nếu có, lấy embedding câu hỏi, kiểm tra vector khác rỗng, đúng model, phiên bản và số chiều. Tìm theo cosine và full-text. Cả hai truy vấn cùng giới hạn theo trợ lý, nhóm, phiên bản chỉ mục đang phục vụ và tài liệu `ACTIVE` chưa xóa. Loại đoạn rỗng.
3. `rank` giữ điểm cosine và điểm văn bản gốc. Áp dụng ngưỡng riêng cho từng kênh trước khi gộp. Chỉ ứng viên đạt ít nhất một ngưỡng mới được xếp hạng. Gộp theo `chunk_id`, cộng đóng góp thứ hạng từ các kênh đạt ngưỡng, sắp ổn định, lấy tối đa K đoạn trong ngân sách context.
4. Java cho đoạn đứng đầu vector [0,70 điểm thứ hạng](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java#L100), cao hơn [ngưỡng 0,45](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java#L36) kể cả khi similarity thấp. Thử K = 5 và trọng số 70/30 để so sánh. Hiệu chỉnh ngưỡng trên tập riêng rồi đánh giá trên các câu chưa dùng để chỉnh.
5. Có đoạn phù hợp thì dùng template RAG, chỉ dựa trên các đoạn đó. Khi không có đoạn đạt ngưỡng, dùng GENERAL và vẫn tính lần embedding đã gọi. Vector sai chiều hoặc truy vấn lỗi phải được ghi nhận là lỗi.

**Ví dụ xuyên suốt.** Với câu “Chính sách bảo hành sản phẩm như thế nào?”, giả sử FAQ và cache đều trượt, không cần dữ kiện riêng. Python chọn nhóm `POLICY`. Nếu có đoạn đủ liên quan, kết quả là RAG với hai mục `EMBEDDING` và `GENERATION`. Khi thay tài liệu bằng đoạn không liên quan và giữ nguyên câu hỏi, kết quả dự kiến là GENERAL với cùng hai thao tác. Nếu bổ sung FAQ phù hợp, nguồn đổi thành FAQ và `usage=[]`.

<a id="du-lieu-ai"></a>

## 5. PostgreSQL thử và quyền ghi

Dùng schema `chatbot_ai` trong database `chatbot_db` riêng trên cùng máy chủ PostgreSQL với Store. Kiểm thử dùng cụm tạm hoàn toàn độc lập. Dùng tài khoản migration riêng. Tài khoản chạy ứng dụng chỉ đọc FAQ và tài liệu, đọc/ghi cache và usage trong schema thử. Kiểm tra bằng truy vấn quyền rằng tài khoản không truy cập được các bảng Chat, Store và dữ liệu AI đang phục vụ Java. Tên bảng dưới đây thuộc schema này.

| Bảng | Dữ liệu và ràng buộc chính |
| --- | --- |
| `faq_entry` | ID, trợ lý, mẫu, câu trả lời công khai, ưu tiên và trạng thái bật. [Bảng hiện tại](../../apps/api/src/main/resources/db/chat/02-chat-support.sql#L47) thiếu phạm vi trợ lý. |
| `ai_answer_cache` | Khóa duy nhất gồm trợ lý, câu chuẩn hóa và phiên bản. Lưu nguồn gốc, nội dung, thời điểm tạo, hạn dùng bắt buộc và số lần trúng. Bản ghi hết hạn được xem là trượt ngay khi đọc. |
| `rag_document` | ID, trợ lý, nhóm tài liệu, phiên bản, trạng thái, cờ xóa, nguồn, cấu hình chia đoạn và thông tin không gian embedding. |
| `rag_chunk` | ID, khóa ngoại sang tài liệu, số thứ tự duy nhất trong tài liệu, nội dung, vector và chỉ mục văn bản. Dùng cùng quy tắc tách từ khi lập chỉ mục và tìm kiếm. |
| `ai_model_usage` | Khóa duy nhất `(request_id, attempt, call_index)`. Ghi thao tác, provider, model, trạng thái, độ trễ, token tùy chọn. Lỗi hạ tầng được ghi log bằng mã đã lọc. Không lưu nội dung chat hoặc prompt ở bảng này. |

[DDL Java](../../apps/api/src/main/resources/db/chat/03-rag.sql#L64) dùng vector 1536 chiều, HNSW cosine và GIN cho full-text. Lấy [cấu hình dev Java](../../apps/api/src/main/resources/application-dev.yml#L16) làm mốc đối chiếu. Tách chỉ mục theo không gian embedding, kể cả khi hai model cùng số chiều. Tách vector giả và vector thật.

**Thứ tự chuẩn bị.** Kiểm tra schema biệt lập và quyền, áp dụng migration trên schema trống, nạp dữ liệu tổng hợp, kiểm tra số dòng, vector và truy vấn mẫu rồi mới mở server thử. Thử lại từ schema trống với cùng phiên bản fixture. Đo thời gian tạo chỉ mục và giữ khóa trên dữ liệu thử. Nếu migration hoặc fixture lỗi, dừng tiến trình thử, khôi phục schema thử từ bản đã kiểm tra hoặc dựng lại bằng migration và fixture tương ứng. Giữ nguyên dữ liệu Java.

**Ranh giới transaction.** Mỗi thao tác DB có phạm vi ngắn. Trả connection trước khi chờ model hay dịch vụ khác. Python có thể đã ghi usage trong khi Spring chưa ghi được tin AI. Ở mốc 2, đối soát hai kết quả bằng `request_id` và `attempt`. Cache công khai không chứng minh tin chat đã được lưu. Spring không cộng lại usage hoặc ghi thêm cache cho lượt FULL.

<a id="van-hanh"></a>

## 6. Thời hạn, lỗi và số đo

- **Danh tính.** [LocalCallerInterceptor](../../apps/chatbot/src/demo_store_chatbot/rpc/server.py#L14) chỉ chấp nhận đúng một `x-demo-service` bằng `store-api` trên loopback. Chỉ dùng dữ liệu giả. Không đưa cookie, JWT, khóa, prompt, nội dung chat hay tài liệu vào log. Chốt xác thực giữa service và giới hạn dữ liệu trước khi dùng dữ liệu thật.
- **Thời gian.** [Controller](../../apps/chatbot/src/demo_store_chatbot/rpc/chatbot_controller.py) giới hạn 18 giây và chừa 200 ms trước deadline client. Thời gian chờ DB, embedding và generation cùng nằm trong ngân sách này. Xem [mục 8](#quyet-dinh) để điều chỉnh.
- **Đồng thời.** Giới hạn RPC, pool DB và số thao tác provider đang chạy. Dùng I/O bất đồng bộ. Khi hết khả năng nhận việc, trả `RESOURCE_EXHAUSTED`. Khi dừng, ngừng nhận RPC, cho lượt đang chạy kết thúc trong hạn, hủy phần còn lại rồi đóng client và pool.
- **Lỗi.** Áp dụng [bảng mã gRPC](../../docs/contracts/chatbot-v1.md#L76). Dữ liệu sai trả `INVALID_ARGUMENT`. Provider tạm ngưng trả `UNAVAILABLE`. Vector sai chiều, đầu ra rỗng hoặc lỗi xử lý nội bộ trả `INTERNAL` với thông báo an toàn. Truyền hủy và hết hạn xuống tác vụ đang chờ, bỏ kết quả muộn. Không tự retry ở client, SDK hoặc router và không gọi bù Java.

**Ghi usage theo thao tác.** Tạo bản ghi trước khi gửi yêu cầu model, cập nhật kết quả sau khi nhận phản hồi. Phân biệt thao tác chưa gửi, thành công, thất bại và chưa rõ kết quả khi mất kết nối sau khi gửi. Giữ các lần gọi đã phát sinh kể cả khi RPC thất bại. Chỉ ghi token khi provider có số liệu, giữ giá trị 0 nếu được trả tường minh. Tên provider/model phản ánh lần gọi thực tế. Không quy đổi thành tiền khi thiếu số liệu hoặc đơn giá.

Khi RPC thành công, trả một [ModelUsage](../../apps/contracts/proto/chatbot/v1/chatbot.proto#L58) cho mỗi thao tác thực tế. Khi RPC lỗi, trạng thái chi tiết nằm trong dữ liệu đối soát Python. Khóa usage chống ghi trùng một dòng, không bảo đảm provider chỉ tính phí một lần. Ghi riêng thời gian chờ DB, truy xuất, từng thao tác model và tổng thời gian Python. Spring sẽ đo toàn RPC và toàn lượt chat ở mốc 2.

<a id="kiem-thu"></a>

## 7. Nghiệm thu và bàn giao cho mốc 2

### Kết quả đã kiểm tra trên Windows

Python 3.12.10, PostgreSQL 18.7 có pgvector, `ollama_mock`, dữ liệu sơn tổng hợp. [Lệnh tái hiện](../../apps/chatbot/README.md#L7). pytest đạt 52 ca không cần DB. Hai ca tích hợp được bỏ qua trong lần chạy thông thường và đạt 2/2 khi [chạy biệt lập](../../apps/chatbot/tests/run_isolated.py). Đã thử Alembic nâng lên head, quay về base và nâng lại. Cụm thử đã dừng và được dọn sau khi chạy.

[Client ở tiến trình riêng](../../apps/chatbot/examples/check_full.py) kiểm tra 10 trường hợp trong một trong hai ca tích hợp. E/G là số thao tác embedding và generation mỗi lượt theo usage. Độ trễ là số đo trong Python ở một lần chạy, làm tròn xuống mili giây. Số 0 có thể là thời gian dưới 1 ms.

| Mã ca | Nguồn kỳ vọng và thực tế | E/G | Độ trễ từng ca (ms) | Lỗi RPC |
| --- | --- | --- | --- | --- |
| shipping, shipping-ascii | FAQ | 0/0 | 0, 0 | Không |
| water-paint | CACHE | 0/0 | 6 | Không |
| order-missing, stock | BUSINESS | 0/0 | 0, 0 | Không |
| warranty, roller, palette | RAG | 1/1 | 19, 10, 9 | Không |
| deleted, unrelated | GENERAL | 1/1 | 10, 9 | Không |

[Ca tích hợp còn lại](../../apps/chatbot/tests/test_pg_full.py) so sánh bộ đếm provider và bản ghi usage, gồm cả đơn đúng chủ và sai chủ. [Unit test](../../apps/chatbot/tests/test_full.py) kiểm tra adapter Gemini bằng SDK giả, lỗi ghi usage, ngưỡng và thứ hạng. Chưa đo p95 dưới tải, chất lượng ngữ nghĩa trên 100 câu có nhãn hay chi phí Gemini thật. Chưa có cuộc gọi giữa Spring và Python.

### Ma trận kiểm thử

Các ca dưới đây là **kỳ vọng cần kiểm chứng** theo [AC2, AC5, AC6](requirements.md#acceptance). Mỗi ca chạy độc lập với fixture xác định, trừ ca chủ đích kiểm tra ghi rồi đọc lại cache. Client gọi cùng RPC `FULL`. Cột E/G là số lần gọi embedding và generation theo bộ đếm của provider giả.

| Ca | Dữ liệu thử hoặc thao tác | Kết quả cần quan sát | E/G |
| --- | --- | --- | --- |
| AC2 · FAQ | “Sơn lót là gì?” và biến thể không dấu, có cả FAQ và cache phù hợp | FAQ thắng. Tắt mẫu rồi làm mới thì CACHE thắng. Cả hai có `usage=[]`. | 0/0 |
| AC2 · CACHE | “Sơn nước là gì?” đã có câu trả lời công khai còn hạn | CACHE, tăng số lần trúng. Đổi trợ lý, phiên bản hoặc cho hết hạn thì trượt. | 0/0 khi trúng |
| AC2 · Ghi cache | Câu công khai mới, lịch sử rỗng, RAG truy xuất nhưng không khớp. Hỏi lại với ID mới. | Lần đầu GENERAL, lần sau CACHE. Câu phụ thuộc lịch sử và nội dung riêng tư không được dùng chung. | 1/1 rồi 0/0 |
| AC5 · BUSINESS | Người A có quyền xem dữ kiện đơn giả. Có mẫu FAQ chung trùng từ khóa “đơn hàng”. | BUSINESS dùng đúng dữ kiện của A, không ghi cache chung. | 0/1 |
| AC5 · Từ chối | Người B hỏi cùng đơn, thiếu fixture hoặc không có dữ kiện. Thử thêm câu tiếp nối. | BUSINESS trả hướng dẫn an toàn, không lộ thông tin của A qua nội dung, cache hoặc log. | 0/0 |
| AC5 · Caller | Thiếu metadata, sai giá trị hoặc lặp metadata | Lần lượt `UNAUTHENTICATED`, `PERMISSION_DENIED`, `PERMISSION_DENIED` trước khi gọi service. | 0/0 |
| AC6 · RAG | Chính sách bảo hành có đoạn đúng nhóm đang hoạt động, cả hai kênh cùng tìm thấy | RAG, đoạn kỳ vọng có trong top K, không lặp, usage theo thứ tự EMBEDDING rồi GENERATION. | 1/1 |
| AC6 · Loại tài liệu | Chỉ có đoạn sai trợ lý, sai nhóm, bị xóa, chưa hoạt động hoặc không liên quan dù đứng đầu vector | GENERAL, không đưa đoạn bị loại vào prompt. Giữ cả hai mục usage. | 1/1 |
| AC6 · Vector lỗi | Provider trả vector sai chiều | `INTERNAL`, không sinh câu trả lời. | 1/0 |
| AC2 · Hợp đồng | UUID sai hoặc lặp, 20 tin cũ, role sai, câu rỗng, mode thiếu, attempt bằng 0 | `INVALID_ARGUMENT`. Thử riêng ca hợp lệ 19 tin, cùng câu chữ khác UUID, token thiếu và token 0. | 0/0 cho ca sai |
| Lỗi provider | Sau một lần embedding thành công, giả lập provider sinh câu tạm ngưng hoặc trả nội dung rỗng. | Lần lượt `UNAVAILABLE` và `INTERNAL`. Giữ số đo embedding và trạng thái lần sinh câu. Không ghi cache hoặc gọi lại. | 1/1 |
| Hết hạn và hủy | Hết thời gian trước khi gửi, trong lúc chờ embedding hoặc client hủy khi đang sinh câu. | `DEADLINE_EXCEEDED` hoặc `CANCELLED`. Tác vụ dừng chờ, không gọi bước kế tiếp, bỏ kết quả muộn. | 0/0, 1/0 hoặc 1/1 |
| Đồng thời và quá tải | Giữ một RPC chậm rồi gửi RPC khác. Thử riêng khi đã đầy giới hạn và khi dừng server. | RPC độc lập hoàn tất khi còn dung lượng. RPC vượt giới hạn nhận `RESOURCE_EXHAUSTED`. Server dừng theo thời gian chờ đã cấu hình. | 0/0 cho RPC bị từ chối |

**Cách kiểm chứng khi triển khai**

1. Dùng unit test cho chuẩn hóa, thứ tự nguồn, chính sách cache và xếp hạng. Mock SDK để kiểm tra mapping model, token, timeout và lỗi Gemini. Giữ các ca [RPC đồng thời](../../apps/chatbot/tests/test_grpc_server.py#L256), [hết hạn](../../apps/chatbot/tests/test_grpc_server.py#L311), [hủy](../../apps/chatbot/tests/test_grpc_server.py#L375) và [dừng server](../../apps/chatbot/tests/test_grpc_server.py#L410).
2. Chạy integration test với PostgreSQL thử, pgvector, full-text thật, vector cố định và provider giả có bộ đếm. Kiểm tra thay đổi trong cache và usage. Sau đó chạy client và server Python ở hai tiến trình. Ghi riêng các ca đã kiểm chứng qua mạng.
3. Lưu bộ câu hỏi tổng hợp, lịch sử, quyền giả, dữ liệu chuẩn và phiên bản cấu hình cùng mã ca. Với từng lần chạy, ghi nguồn kỳ vọng/thực tế, ID đoạn kỳ vọng và top K thực tế, số lần gọi theo thao tác, usage, độ trễ và mã lỗi đã lọc. Ghi rõ số ca đạt, trượt và chưa chạy.
4. Báo cáo tỷ lệ câu có đoạn đúng trong top K trên các câu có đáp án và tỷ lệ chọn nhầm RAG trên các câu ngoài phạm vi. Đo p50/p95 theo nguồn, thông lượng và tỷ lệ lỗi với tải và cấu hình đã ghi. Vector giả kiểm tra thuật toán trên dữ liệu kiểm soát được. Chất lượng ngữ nghĩa cần đánh giá riêng với embedding thật.

**Điều kiện bàn giao.** Cả năm nguồn được chứng minh qua cùng RPC, các ca quyền và RAG có kết quả đối chiếu, FAQ/CACHE không gọi model, các lỗi và hủy không phát sinh gọi bù. Lưu bộ thử để [mốc 2 đo Java và chạy lại với Spring](tasks.md#moc-2) trên cùng điều kiện. Nêu rõ khác biệt đã biết của BUSINESS và RAG Java. Kết quả PY-01 hoặc đo bằng provider giả chưa đủ để kết luận về tốc độ hệ thống tích hợp.

<a id="quyet-dinh"></a>

## 8. Quyết định đã chốt và thông số cần đo lại

| Nội dung | Đã chọn cho demo | Khi nào cần xem lại |
| --- | --- | --- |
| Dữ liệu | `chatbot_db` riêng, PostgreSQL + pgvector. SQLAlchemy Core Async, psycopg 3, Alembic. | Tách máy chủ khi có số đo tranh chấp tài nguyên. |
| Provider | Gemini là provider chính dự kiến, `gemini-3.5-flash-lite` và `gemini-embedding-2` 1536 chiều. Mặc định chạy `ollama_mock`. Tách không gian và chỉ mục vector. | Kiểm tra khả dụng, giá, quota và chất lượng tiếng Việt với dữ liệu được phép. Cần tạo vector đúng model khi đổi chỉ mục. |
| FAQ/cache | FAQ nạp từ DB vào RAM, làm mới khi có yêu cầu sau 60 giây. Cache GENERAL có danh sách câu công khai, TTL 24 giờ, tách trợ lý, model và phiên bản. Chưa dùng Redis. | Đo tỷ lệ trúng và độ trễ DB. Khi cache lỗi, tiếp tục nếu các nguồn còn lại khả dụng. |
| BUSINESS | Mốc 1 mô phỏng A và B, chỉ chuyển trạng thái được phép cho provider. Mốc 2 Python gọi Spring qua `GetOrderContext`. | Xác minh quyền từ lượt và chủ đơn. `PAID` chỉ nói về thanh toán. Không suy ra vận chuyển. |
| RAG | Tối đa 10 ứng viên mỗi kênh. Thử ngưỡng cosine 0,75 và full-text 0,05 cho fixture. Weighted RRF, hằng số 60, trọng số 70/30, lấy 5 đoạn. | Hiệu chỉnh độc lập bằng tập câu hỏi tiếng Việt có nhãn. Mục tiêu thử 100 câu, hit@5 ≥ 90%, nhận nhầm ≤ 5%, chưa đo thực tế. |
| Thời hạn và đối soát | Client 20 giây, server 18, embedding 5, generation 12. Tối đa 20 RPC, 4 lần gọi mỗi loại model đồng thời, pool 5. Không tự retry. Ghi trước và sau mỗi thao tác. | Không ghi được bản đầu thì dừng trước khi gọi. Nếu chỉ lỗi cập nhật cuối, ghi cảnh báo, giữ câu trả lời hợp lệ. Lúc khởi động chuyển PENDING trên 1 giờ sang UNKNOWN. Đo tải cùng worker Spring ở mốc 2. |
