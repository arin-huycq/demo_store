# Chatbot Python · Yêu cầu chuyển trực tiếp sang FULL

[Lộ trình ba mốc](tasks.md) · [Kiến trúc và trách nhiệm](architecture-evolution.md#full) · [Hợp đồng v1](../../docs/contracts/chatbot-v1.md#generate-reply) · [ADR 0001](../../docs/decisions/0001-grpc-chat.md)

**Mục tiêu** · Với mỗi lượt `USER_AI` được giao cho Python, Spring gọi unary `GenerateReply` với `routing_mode=FULL`. Python tự chọn nguồn, dựng prompt, truy xuất dữ liệu AI và gọi provider khi cần. Spring sở hữu phiên, quyền, dữ liệu Store, hội thoại, thứ tự xử lý, liên kết tin hỏi với tin đáp và realtime.

**Hiện trạng** · [BE-01](be-01.md) tiếp tục dùng router Java. [Python độc lập](../../apps/chatbot/README.md#py-01) nhận `FULL` trên [schema v1](../../apps/contracts/proto/chatbot/v1/chatbot.proto#L14). Việc nối Spring thuộc mốc 2.

## 1. Phạm vi và quyền sở hữu

| Thành phần | Trách nhiệm khi chạy FULL |
| --- | --- |
| React | Gửi và đọc tin qua Spring, nhận `message.created` qua SockJS/STOMP. Trang chat và widget dùng cùng lịch sử, hợp nhất theo `messageId`. |
| Spring Boot | Xác thực, kiểm tra thành viên, lọc ngữ cảnh được gửi, quản lý `messages` và `ai_reply_requests`, kiểm tra kết quả và phát sự kiện sau commit. Chat người với người hoạt động độc lập với Python. |
| Python | Chạy router, classifier, FAQ, cache, BUSINESS, RAG, GENERAL, prompt, embedding và provider. Ghi usage chi tiết từng lần gọi. Chạy được với dữ liệu và provider giả. |
| Dữ liệu AI | Python sở hữu FAQ, cache, tài liệu, đoạn văn bản, chỉ mục và dữ liệu nhập sau chuyển giao. Dùng database và tài khoản riêng. Spring giữ API admin, quyền người dùng và trạng thái cần hiển thị. |

Python không đọc trực tiếp bảng Store. Spring không đọc bảng AI sau chuyển giao. Mỗi service chỉ ghi dữ liệu thuộc quyền mình. Việc di chuyển luồng nhập tài liệu hiện có thuộc [mốc 3](tasks.md#moc-3). Python gọi gRPC ngược về Spring để tra đơn ở mốc 2. Streaming và hàng đợi cho tài liệu lớn có phạm vi riêng.

## 2. Nguồn trả lời và dữ liệu thử

[Mốc 1](tasks.md#moc-1) phải chứng minh router Python xử lý đủ năm nguồn qua cùng một RPC. Theo [luồng FULL](moc-1-python-ai.md#luong-full), kiểm tra phạm vi dữ liệu trước khi dùng nguồn công khai, sau đó xét các nguồn đủ điều kiện từ trên xuống. Dừng khi có kết quả hợp lệ. Đối chiếu [ma trận AC2, AC5 và AC6](moc-1-python-ai.md#kiem-thu).

| Nguồn | Quy tắc và ca cần thử |
| --- | --- |
| FAQ | Chuẩn hóa câu hỏi tiếng Việt. Khi FAQ và cache cùng khớp, FAQ thắng. Không gọi embedding hay LLM. |
| CACHE | Chỉ tái sử dụng câu trả lời công khai, độc lập với người dùng, phiên và lịch sử. Kiểm tra trợ lý, phiên bản và hạn dùng. Khi trúng, không gọi provider. |
| BUSINESS | Dùng dữ kiện đã lọc và được phép sử dụng. Thử [dữ kiện giả theo quyền từng người dùng](moc-1-python-ai.md#business). Khi câu hỏi cần dữ liệu cá nhân mà thiếu quyền hoặc dữ kiện, trả hướng dẫn an toàn, không suy đoán hay ghi cache chung. |
| RAG | Chỉ truy xuất tài liệu đang hoạt động, đúng nhóm và đủ liên quan. Ghi nhận chất lượng top K, câu ngoài phạm vi và vector sai chiều. |
| GENERAL | Dùng câu hỏi và lịch sử đã lọc khi các nguồn trước không phù hợp. Kiểm tra cả câu hỏi không có tài liệu liên quan dù chỉ mục có dữ liệu. |

`GENERAL` là một giá trị của `source` do Python trả về. Mọi nguồn trên đều dùng `routing_mode=FULL`. Một lượt có thể phát sinh nhiều thao tác model nhưng chỉ có một nguồn trả lời cuối.

## 3. Các điểm xuất phát cần đo

| Mã nguồn hiện tại | Tác động đến thiết kế |
| --- | --- |
| [AiChatService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java) và [AiReplyTransactions](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiReplyTransactions.java) | Trước BE-01, listener sau commit gọi worker giữ khóa qua router. Trong ca router giả chậm, M2 đã commit khi M1 còn chờ và Hikari báo 0 connection bận lúc kiểm tra. Chạy lại kịch bản với RPC chậm ở [mốc 2](tasks.md#moc-2). |
| [MessageService](../../apps/api/src/main/java/com/quochuy/chat/message/service/MessageService.java) và [MessageMapper](../../apps/api/src/main/resources/mapper/MessageMapper.xml) | Tin USER mới trong `USER_AI` và yêu cầu AI cùng transaction. Lịch sử lấy tối đa 20 tin USER kết thúc tại tin đích. |
| [Router](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java#L63) và [Business resolver](../../apps/api/src/main/java/com/quochuy/ai/business/AiBusinessContextResolver.java#L31) | Nhánh BUSINESS hiện trả danh sách dữ kiện rỗng. Tra cứu đơn hàng thật là tính năng mở rộng. Cần fixture có dữ kiện để kiểm thử nhánh này. |
| [HybridRagRetriever](../../apps/api/src/main/java/com/quochuy/ai/rag/retrieval/HybridRagRetriever.java#L97) và [SQL tìm kiếm](../../apps/api/src/main/resources/mapper/RagChunkMapper.xml#L15) | Đoạn đứng đầu theo vector nhận 0,70 điểm thứ hạng, vượt ngưỡng 0,45 dù độ tương đồng thấp. Đo tỷ lệ GENERAL và kiểm tra cả câu hỏi không liên quan. |
| [RagImportService](../../apps/api/src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java#L50) và [admin React](../../apps/web/src/admin.tsx#L181) | Java đã nhập tài liệu, tạo embedding từng đoạn rồi trả `documentId`. Khi chuyển luồng nhập phải giữ kết quả hiển thị đúng. Thiết kế job nền có tiêu chí riêng tại AC7. |

Các nhận định trên đến từ mã nguồn. Chưa có số đo tải, thời gian giữ khóa hay chất lượng model thực tế.

## 4. Luồng chat qua Spring

[Mốc 2](tasks.md#moc-2) giữ ranh giới transaction của [BE-01](../../docs/decisions/0002-ai-reply-queue.md). Cấu hình chọn Java cũ hoặc Python `FULL` cho trọn lượt. Khi đã chọn, giữ quyết định đó đến khi lượt kết thúc.

1. **T1 · Nhận tin.** Spring kiểm tra thành viên và chống gửi trùng. Chỉ thêm yêu cầu `PENDING` cùng transaction với tin USER mới trong `USER_AI`. HTTP trả tin đã lưu. Tin AI và chat người với người không tạo lượt.
2. **T2 · Nhận việc.** Worker lấy lượt đầu đủ điều kiện, tăng `attempt`, đặt lease và đọc tối đa 20 tin USER theo thứ tự đến hết tin đích. Kiểm tra tin, hội thoại và quyền rồi commit trước khi định tuyến.
3. **Ngoài transaction.** Với `FULL`, [AiChatService](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java#L34) chuyển trực tiếp [AiReplyWork](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java) qua client gRPC. Bỏ qua router Java, kể cả tra FAQ, cache, BUSINESS, embedding, RAG và dựng prompt. Áp dụng [quy tắc request, thời hạn và lỗi](../../docs/contracts/chatbot-v1.md#generate-reply). Hai bên đều giải phóng transaction, khóa và connection DB trước khi chờ dịch vụ khác hoặc model.
4. **Kiểm tra phản hồi.** Đối chiếu `request_id` và `attempt` với request đã gửi, kiểm tra nội dung, nguồn và usage. Chấp nhận danh sách usage rỗng khi không gọi model và nhiều mục khi có nhiều thao tác. Phân biệt token thiếu với số 0.
5. **T3 · Ghi kết quả.** Kiểm tra lại claim, lease, trạng thái, hội thoại, trợ lý, quyền và tin gốc. Chỉ worker còn quyền mới ghi tin AI, cập nhật hội thoại và hoàn tất lượt trong cùng transaction. Nếu ghi lỗi, rollback toàn bộ phần ghi chat. Realtime và thông báo chỉ chạy sau commit. Đường `FULL` không ghi cache hoặc cộng lại chi phí model ở Spring.

<a id="be-01-policy"></a>

### Chính sách BE-01 tiếp tục áp dụng

- Mỗi hội thoại xử lý tuần tự theo số lượt. M2 vẫn commit trong khi M1 chờ RPC. Hội thoại khác có thể xử lý song song.
- `PENDING → PROCESSING → COMPLETED` hoặc `FAILED`. Worker tìm lại `PENDING` sau restart. Lease mặc định 120 giây giới hạn quyền ghi. Bộ quét chuyển lượt hết hạn sang `FAILED` với `LEASE_EXPIRED`. Kết quả cũ không thể hoàn tất hay làm thất bại attempt mới.
- Khi lỗi hoặc nội dung rỗng, ghi `FAILED` và mã lỗi đã lọc nếu claim còn hiệu lực. Không tạo tin AI, không tự retry và không gọi bù Java. Lỗi sau commit không thay đổi phản hồi HTTP trước đó. Người dùng thử lại bằng tin mới.
- Một lượt chỉ lưu tối đa một tin đáp. Nếu mất kết nối sau khi gửi, provider vẫn có thể đã tính phí. Đánh dấu kết quả chưa rõ để đối soát.

## 5. Dữ liệu RAG và nhập tài liệu

- **[Truy xuất ở mốc 1](moc-1-python-ai.md#rag).** Dùng dữ liệu thử với pgvector và full-text search. Phân biệt mã trợ lý chat `general` với nhóm tài liệu `POLICY`, `USER_GUIDE`, `FAQ`, `COMMON`. Lưu phiên bản embedding, số chiều và cấu hình chia đoạn. Khi đổi không gian vector, tạo và đánh giá chỉ mục riêng.
- **Nhập tài liệu ở mốc 3.** Spring kiểm tra quyền admin. Python tiếp quản đọc PDF, text, ảnh, chia đoạn, embedding theo lô và lập chỉ mục. Đối chiếu định dạng với UI, hỗ trợ hoặc từ chối rõ DOCX. Lưu checksum, nguồn và số trang. Chỉ kích hoạt phiên bản hoàn tất. Khi lỗi, giữ bản đang phục vụ. Xác minh trạng thái hiển thị và dữ liệu mới trước khi tắt luồng Java.
- **Mở rộng theo nhu cầu.** [Hợp đồng job nền](../../docs/contracts/chatbot-v1.md#document-jobs) mô tả kho tệp dùng chung, outbox, RabbitMQ, worker Python và tiến độ admin cho tài liệu lớn. Từng job cần xử lý được sự kiện trùng và mất kết nối. Có thể nghiệm thu luồng chat unary độc lập với broker tài liệu.

<a id="rollback"></a>

## 6. Chuyển dữ liệu, vận hành và quay lui

1. Kiểm kê `faq_entry`, `ai_answer_cache`, `rag_document`, `rag_chunk`, `rag_import_job`, tệp gốc và `ai_message_usage` theo schema thực tế. Thử migration trên DB trống và bản sao dev. Đối chiếu ID, số dòng, checksum, nhóm, phiên bản, kích thước vector và truy vấn mẫu. Giữ lịch sử usage. Chỉ chuyển cache đã kiểm tra quyền riêng tư.
2. Đo cùng bộ câu hỏi, provider, tải và tài nguyên trên Java và `FULL`. Tách p50/p95 toàn lượt, thời gian RPC, thời gian tại Python, chờ hàng đợi và chờ DB. Đo thông lượng, lỗi, chất lượng, quota, RAM và chi phí theo nguồn. Ghi ID, attempt và số đo đã lọc. Không ghi nội dung hội thoại, tài liệu, thông tin xác thực hay bí mật.
3. Thử trên nhóm hội thoại được chọn. Dùng bản sao AI tách biệt trong lúc đối chiếu. Trước khi chuyển quyền ghi, tạm ngưng nhập hoặc đồng bộ thay đổi và xác minh không bỏ sót tài liệu. Chỉ một bên ghi mỗi tập dữ liệu. Không chạy cả hai router trên một lượt thực.
4. Nếu vượt ngưỡng đã chốt, ngừng giao lượt mới cho Python, chờ lượt đang chạy kết thúc hoặc vô hiệu hóa quyền ghi của chúng. Đối soát request, usage, tài liệu và dữ liệu thay đổi. Khôi phục dữ liệu và quyền ghi tương thích trước khi chuyển lượt mới về Java. Kiểm tra lại chat, nhập tài liệu và lịch sử. Không phát lại lượt có kết quả chưa rõ.
5. Chỉ gỡ phần AI Java sau khi diễn tập quay lui thành công, xác nhận không còn luồng phụ thuộc và lưu phiên bản có thể phục hồi. Giữ kiểm tra quyền, hàng đợi, transaction chat và realtime ở Spring.

<a id="acceptance"></a>

## 7. Tiêu chí nghiệm thu

| Mã | Phạm vi | Kết quả cần chứng minh |
| --- | --- | --- |
| AC1 | Mốc 2 · Trang chat và widget | Gửi tin, nhận realtime và tải lại lịch sử. UUID tin hỏi khớp request xuyên hai service. Có đúng một tin AI cho lượt thành công trên DB và UI. |
| AC2 | Mốc 1 và 2 · Năm nguồn | Cùng bộ câu hỏi, Python chọn đúng nguồn. Ở mốc 2, mỗi ca hợp lệ đi qua đúng một `GenerateReply(FULL)`, mỗi nhánh AI Java có 0 lần gọi. FAQ/CACHE có 0 lần gọi model. Chat người với người có 0 RPC. |
| AC3 | Mốc 2 · RPC chậm | Giữ M1 ở C1. M2 của C1 commit và chờ M1. M3 ở C2 có thể hoàn tất với worker và dung lượng RPC còn trống. PostgreSQL và Hikari xác nhận tác vụ chờ không giữ khóa, transaction hay connection. |
| AC4 | Mốc 2 · Lỗi, trùng, restart | Thử quá tải, timeout, hủy, response sai, rollback, giao trùng, mất quyền và kết quả muộn. Tối đa một tin AI, không gọi bù, không mất lượt chờ, M1 không dùng M2. Lượt sau vẫn chạy. |
| AC5 | Mốc 1 và 2 · Quyền và BUSINESS | Thử hai người dùng với dữ kiện giả, thiếu quyền và thiếu danh tính service. Không lộ dữ kiện qua cache, log hay câu trả lời. Ở mốc 2, thử thêm đơn đúng chủ, sai chủ, không tồn tại và Spring quá hạn. |
| AC6 | Mốc 1 và 2 · RAG | Thử tài liệu đúng nhóm, sai nhóm, đã xóa, thiếu liên quan và vector sai chiều. Báo cáo top K, tỷ lệ nhận nhầm và đối chiếu với Java. |
| AC9 | Mốc 3 · Vận hành | Chạy lại AC1–AC6 sau chuyển đổi. Kiểm tra nhập tệp hợp lệ, hỏng và chỉ mục dở dang. Diễn tập mất Python và quay lui, đối soát quyền ghi, dữ liệu và chi phí. Chat người với người vẫn hoạt động. |

### Tiêu chí dành cho phần mở rộng riêng

Giữ mã cũ để truy vết. Hai tiêu chí này nằm ngoài điều kiện hoàn tất ba mốc.

- **AC7 · Tài liệu lớn qua RabbitMQ.** Thử PDF 500 trang, checksum sai, mất broker, restart worker, giao trùng và sự kiện đến muộn. UI hiển thị đúng tiến độ sau reload. Chỉ một phiên bản hợp lệ được kích hoạt.
- **AC8 · Streaming.** Thử client đọc chậm, hủy, mất kết nối và nhận lại sự kiện. Không lưu mảnh dở dang. Tin cuối thay thế nội dung tạm và xuất hiện đúng một lần sau reload trên cả hai giao diện.

## 8. Các quyết định còn mở

| Khi cần chốt | Quyết định |
| --- | --- |
| [Mốc 1](moc-1-python-ai.md#quyet-dinh) | Đã chọn database riêng, Gemini và Ollama mô phỏng. Cần đánh giá ngưỡng RAG, chất lượng model thật và thông số hiệu suất. |
| Mốc 2 | Cơ chế xác thực service, lọc nội dung và giới hạn byte/token. Chọn transport, loại stub, giới hạn đồng thời, xử lý quá tải, deadline theo lease, thời điểm cố định đường xử lý và cách lưu số đo RPC tại Spring. |
| Mốc 3 | Kho tệp, quy trình nhập, đồng bộ thay đổi, cách khôi phục quyền ghi, ngưỡng p95, thông lượng, tỷ lệ lỗi, chất lượng và ngân sách dựa trên số đo mốc 2. |
