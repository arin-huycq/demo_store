# Dựng lại schema chat cho BE-01

[Kiểm kê chỉ đọc](../src/main/resources/db/chat/inspect.sql) · [Bài học transaction](../../../specs/chatbot-python/be-01.md) · [Khôi phục Store từ bản sao lưu](../../../docs/database-migration.md)

**Phạm vi.** Đã tra 42 commit trong các ref Git có trên máy và không tìm thấy DDL chat gốc. Các file dưới đây dựng lại cấu trúc từ model, mapper và service Java trên `react-spring-python`. Chưa đối chiếu với catalog của DB thực tế. Ưu tiên schema từ bản sao lưu đáng tin cậy nếu có. Script không phục hồi nội dung cũ, tài khoản, FAQ, tài liệu hay embedding.

## 1. Xác định bảng thiếu

Có thể mở các file SQL bằng pgAdmin hoặc dùng `psql`. Từ PowerShell, trỏ `BE01_DEV_DSN` tới **bản sao Store dev**. Ví dụ dưới đây chỉ minh họa tên DB và tài khoản. Không đặt mật khẩu vào file repo.

```powershell
Set-Location 'C:\Learn\React\thuchanh\spring-react\demo_store\apps\api'
$env:BE01_DEV_DSN = 'host=127.0.0.1 port=5432 dbname=store_dev_copy user=store_dev'
$db = '.\src\main\resources\db'
psql -X --dbname $env:BE01_DEV_DSN -v ON_ERROR_STOP=1 -f "$db\chat\inspect.sql"
```

Truy vấn chỉ đọc metadata. Kiểm tra tên DB và `search_path` trước. Mapper Store có chỗ ghi rõ `public`, một số mapper khác dùng tên bảng không kèm schema.

| Kết quả | Cách xử lý |
| --- | --- |
| `MISSING_TABLE` | Chọn script chứa bảng thiếu. Nếu thiếu cả `users`, khôi phục phần Store trước. |
| `MISSING_COLUMNS` | So sánh với mapper và DDL, lập thay đổi riêng cho bảng đó. `CREATE TABLE IF NOT EXISTS` bỏ qua bảng đã tồn tại. |
| `COLUMNS_PRESENT` | Đã thấy tên cột. Đọc thêm kiểu, default và index ở hai kết quả cuối. Kiểm tra `\d public.messages` trong psql nếu cần so sánh khóa ngoại. |

Đối với API, cần `public.users(user_id uuid PRIMARY KEY)` và dữ liệu Store có sẵn. `UserMapper.findById` và `getAdminId` còn dùng `roles` và `user_roles`. Phần kiểm kê người dùng chỉ xét các cột liên quan trực tiếp đến chat. Khi chỉ muốn học BE-01 trên PostgreSQL trống, dùng [bộ test biệt lập](../../../specs/chatbot-python/be-01.md#powershell) có bảng `users` tối thiểu trong schema test riêng.

## 2. Thứ tự tạo bảng

| Thứ tự | Script | Bảng và nguồn đối chiếu |
| --- | --- | --- |
| 1 | [01-chat.sql](../src/main/resources/db/chat/01-chat.sql) | `conversations`, `messages`, `conversation_participants`, `direct_conversation_pairs`, `ai_conversation_pairs` và kiểu `message_status`. Xem [ConversationService](../src/main/java/com/quochuy/chat/conversation/service/ConversationService.java) và [MessageMapper](../src/main/resources/mapper/MessageMapper.xml). |
| 2 | [02-chat-support.sql](../src/main/resources/db/chat/02-chat-support.sql) | `ai_message_usage`, `notifications`, `faq_entry` và `ai_answer_cache`. Xem [các mapper](../src/main/resources/mapper/) và [router](../src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java). |
| 3 | [be01-ai-reply-requests.sql](../src/main/resources/db/be01-ai-reply-requests.sql) | `ai_reply_requests` phụ thuộc vào tin nhắn và hội thoại. Chỉ áp dụng khi bảng này chưa có. |
| 4 | [03-rag.sql](../src/main/resources/db/chat/03-rag.sql) | `rag_import_job`, `rag_document`, `rag_chunk`. Cần cho nhánh RAG và luồng nhập tài liệu Java. Kiểm tra [RagChunkMapper](../src/main/resources/mapper/RagChunkMapper.xml) và [RagImportService](../src/main/java/com/quochuy/ai/rag/importjob/RagImportService.java). |

```mermaid
erDiagram
    users ||--o{ conversation_participants : joins
    conversations ||--o{ conversation_participants : includes
    conversations ||--o| ai_conversation_pairs : assistant
    conversations ||--o| direct_conversation_pairs : direct
    conversations ||--o{ messages : contains
    messages ||--o| ai_reply_requests : question
    messages o|--o| ai_reply_requests : answer
    messages ||--o{ ai_message_usage : question
    users ||--o{ notifications : receives
    rag_import_job o|--o{ rag_document : imports
    rag_document ||--o{ rag_chunk : contains
```

**Những điểm quan trọng khi đọc DDL**

- `ConversationMapper.insertConversation` và `ConversationParticipantMapper.insertParticipant` dùng `useGeneratedKeys`. Hai khóa UUID được đặt ở cột đầu và có `DEFAULT gen_random_uuid()`. Kiểu `message_status` phải chấp nhận `SENT` và `FAILED` do SQL ép kiểu trực tiếp. `sender_type` và `type` dùng `text` có `CHECK` tương ứng enum Java.
- `messages` tham chiếu hội thoại, còn `conversations.last_message_id` trỏ ngược về tin. Vì vậy tạo hai bảng trước rồi thêm khóa ngoại. Với schema mới, khóa ghép theo `conversation_id` bảo đảm tin cuối và mốc đã đọc thuộc cùng hội thoại. Đây là lựa chọn thiết kế khi dựng lại. Các bảng hiện hữu giữ khóa cũ nếu đã có FK từ tin cuối đến `messages`.
- Các unique key cho `ON CONFLICT` phải khớp đúng nhóm cột. Kiểm tra `(sender_user_id, client_message_id)`, `(conversation_id, user_id)`, `(user_1_id, user_2_id)`, `(user_id, assistant_code)` và `(assistant_code, normalized_question)`. Java chuẩn hóa cặp chat trực tiếp bằng `UUID.compareTo`. Tin AI có `sender_user_id` và `client_message_id` rỗng. Việc chống trùng tin AI do BE-01 quản lý.
- Dùng `timestamptz` cho `OffsetDateTime` ở chat và `timestamp` cho `LocalDateTime` ở RAG. Các ràng buộc, index phụ và giá trị mặc định là lựa chọn suy ra khi dựng lại. Không áp dụng chính sách xóa dây chuyền mới cho dữ liệu chat cũ.
- Các script 01–03 không xóa bảng hoặc ghi dữ liệu nghiệp vụ. Script 01 có thể thêm index và FK vào bảng đã có. Thao tác đó có thể khóa bảng hoặc thất bại nếu con trỏ tin cuối sai hội thoại. Nếu lỗi, kiểm tra dữ liệu trên bản sao trước khi quyết định cách sửa.

## 3. Áp dụng trên bản sao Store sau khi xem kết quả

Dừng API đang ghi vào bản sao. Trong cùng phiên PowerShell, chạy nhóm dưới nếu thiếu các bảng chat. Mỗi lệnh `--single-transaction` sẽ rollback nhóm đó nếu có lỗi SQL với `ON_ERROR_STOP=1`.

```powershell
psql -X --dbname $env:BE01_DEV_DSN -v ON_ERROR_STOP=1 --single-transaction `
  -c 'SET LOCAL search_path TO public' `
  -f "$db\chat\01-chat.sql" -f "$db\chat\02-chat-support.sql"
if ($LASTEXITCODE -ne 0) { throw 'Kiểm tra schema chat và các khóa ngoại' }
```

Nếu thiếu riêng `02-chat-support.sql`, kiểm tra index duy nhất `messages(conversation_id, message_id)` do 01 tạo. Nhóm tạo bảng usage dùng index này. Khi chỉ thiếu bảng `ai_reply_requests` và chat cũ đã có đủ khóa, có thể áp dụng riêng lệnh tiếp theo.

```powershell
psql -X --dbname $env:BE01_DEV_DSN -v ON_ERROR_STOP=1 --single-transaction `
  -c 'SET LOCAL search_path TO public' -f "$db\be01-ai-reply-requests.sql"
```

**Phần pgvector.** Bỏ qua phần này khi chỉ chạy test với router giả. Router Java thật có thể tìm tài liệu sau khi trượt FAQ, cache và BUSINESS, kể cả khi cuối cùng chọn GENERAL. Để chạy nhánh đó, kiểm tra máy chủ có pgvector hỗ trợ HNSW, extension ở `public` và số chiều bằng `AI_EMBEDDING_DIMENSIONS`. Mặc định của repo là 1536. Nếu dùng số chiều khác, đối chiếu cả cấu hình và kiểu cột trước khi tạo index. File 03 có `CREATE EXTENSION IF NOT EXISTS vector` nên tài khoản cần quyền phù hợp khi extension chưa có.

```powershell
psql -X --dbname $env:BE01_DEV_DSN -v ON_ERROR_STOP=1 --single-transaction `
  -c 'SET LOCAL search_path TO public' -f "$db\chat\03-rag.sql"
```

Luồng ghi đang dùng `RagChunkMapper.batchInsert`. Nhóm trợ lý lấy từ `rag_document.assistant_code` khi tìm kiếm. Đoạn `insert` đơn lẻ trong XML không có method tương ứng trong interface, có dấu phẩy thừa và dùng DTO khác. DDL bám theo đường ghi đang được gọi.

Sau khi tạo bảng, chạy lại `inspect.sql`, kiểm tra các cột, constraint, quyền của tài khoản API và quyền sử dụng sequence. Kiểm tra riêng RAG nếu đã áp dụng file 03.

```sql
SELECT pg_typeof(embedding_vector), pg_typeof(chunk_tsv)
FROM public.rag_chunk LIMIT 1;

SELECT id FROM public.rag_chunk
WHERE chunk_tsv @@ plainto_tsquery('simple', 'demo')
ORDER BY embedding_vector <=> array_fill(1::real, ARRAY[1536])::vector
LIMIT 1;
```

Bảng trống có thể trả 0 dòng. Cả hai câu SQL phải phân tích được mà không báo thiếu bảng, cột, kiểu hay toán tử. Script chỉ tạo cấu trúc. Không có tài liệu nào được tự động nạp.

## 4. Tự kiểm tra bằng JUnit

Theo [hướng dẫn PowerShell](../../../specs/chatbot-python/be-01.md#powershell) để khởi động container riêng và lấy `BE01_TEST_PORT`. Sau đó từ `apps/api` chạy từng lệnh.

```powershell
.\mvnw.cmd '-Dtest=Be01IT#generatedIdsAndPairConstraintsSupportBothConversationTypes' test
.\mvnw.cmd '-Dtest=Be01IT#supportTablesMatchTheFaqCacheAndNotificationMappers' test
.\mvnw.cmd '-Dtest=Be01IT' test
```

Hai ca đầu kiểm tra UUID tự sinh, tái sử dụng cặp chat, upsert cache, đọc FAQ và đánh dấu thông báo. Cả lớp kỳ vọng 14 ca. Các test dùng chính script 01, 02 và BE-01. Phần RAG cần pgvector được kiểm tra riêng. Mã test đã biên dịch, chưa thực thi JUnit hay SQL.
