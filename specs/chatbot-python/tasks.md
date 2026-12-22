# Lộ trình chuyển dịch vụ chatbot sang Python

[Tiêu chí AC1–AC9](requirements.md) · [Hợp đồng v1](../../docs/contracts/chatbot-v1.md) · [Phạm vi từng giai đoạn](architecture-evolution.md) · [Quy trình đóng góp](../../CONTRIBUTING.md)

**Mốc bàn giao trên `react-spring-python`** · `5cf98eb` có PY-00 đến PY-01. `7f0061c` có [BE-01](be-01.md) và kết quả 19/19 ca đạt trên bộ thử Java. [Tiếp nhận BE-02](#be-02) là bước tiếp theo. BE-02 và INT-01 chưa triển khai tại mốc này. BASE-01 và BASE-02 cần số liệu riêng trước khi kết luận về hiệu năng.

Mỗi mã xác định một phạm vi có thể review độc lập. Khi cập nhật trạng thái, liên kết đến thay đổi và bằng chứng kiểm chứng, ghi rõ các phụ thuộc còn thiếu. Tách kết quả kiểm tra trên môi trường giả lập khỏi kết quả tích hợp nhiều tiến trình.

## Giai đoạn 0 · Thiết lập số liệu đối chiếu cho Java

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| BASE-01 | Lập bộ câu hỏi giả cho FAQ, cache, BUSINESS có và thiếu dữ kiện, RAG đúng và sai nhóm, GENERAL, chat người với người. Ghi nguồn, số lần gọi model, độ trễ và nội dung kỳ vọng. | Có ca cố định cho mỗi nhánh. Ghi rõ BUSINESS hiện cần giả lập dữ kiện. Có câu không liên quan dù DB có vector. |
| BASE-02 | Dùng PostgreSQL dev và model giả có thể tạm dừng. Gửi M1, M2 cùng hội thoại và một tin ở hội thoại khác. Ghi thời điểm commit, khóa, transaction và số connection bận. | Có bảng đo trước thay đổi. Phân biệt chờ khóa với chờ mượn connection. Giữ nguyên kịch bản để chạy lại ở BE-02. |

## Giai đoạn 1 · Python tối thiểu và hợp đồng chung

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| PY-00 | Dựng package trong `apps/chatbot` bằng uv, tách cấu hình, mã nguồn và test. Chọn phiên bản Python tương thích các dependency. | Từ môi trường sạch có thể cài theo lockfile, import package và chạy test không cần khóa thật. |
| PY-00A | Viết nghiệp vụ GENERAL thuần Python với provider giả trả câu cố định, chậm, rỗng hoặc phát sinh lỗi. Chưa cần mạng hoặc DB. | Đổi provider bằng cách truyền dependency. Có test thành công, nội dung rỗng và hủy tác vụ. |
| RPC-01 | Định nghĩa hợp đồng unary theo mục 2 của hợp đồng v1. Sinh mã Java và Python từ cùng schema. | Java và Python đọc lại cùng mẫu tiếng Việt. Phân biệt số token bằng 0 với số token bị thiếu. |
| PY-01 | Dựng server `grpc.aio` gọi nghiệp vụ PY-00A. Kiểm tra request, ánh xạ lỗi, xử lý deadline và dừng server có kiểm soát. | Client thử nhận đúng ID, attempt, source và usage. Một RPC chậm không làm dừng một RPC độc lập. |

**Ranh giới kiểm chứng** · [Client mẫu](../../apps/chatbot/examples/py01_client.py) gọi gRPC cục bộ mà không cần Spring, RabbitMQ hoặc Gemini. Việc nối ứng dụng Spring vào luồng này thuộc giai đoạn 2.

## Giai đoạn 2 · Nối Spring với Python mà không giữ khóa

**BE-01** · [Kết quả và quy trình xác minh](be-01.md#powershell) bao gồm tình huống một câu hỏi mới được lưu khi lượt trước vẫn chờ router Java giả.

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| BE-01 | Tạo cơ chế lưu lượt AI cùng tin người dùng. Chọn thứ tự theo hội thoại, trạng thái lỗi và cách phục hồi khi worker chết. Tách transaction nhận việc, chờ bên ngoài và ghi kết quả. | Gửi trùng cùng tin chỉ tạo một yêu cầu. Khi restart sau commit, lượt chờ vẫn được tìm thấy. Tin AI và chat người với người không tạo lượt. |
| [BE-02](#be-02) | Thêm client gRPC dùng lại channel, giới hạn đồng thời, deadline và cờ chọn GENERAL Java hoặc Python. Truyền tin đích và lịch sử đến adapter. | Chạy lại kịch bản BASE-02 với server giả. Đối chiếu AC3 và AC4. |
| INT-01 | Nối PY-01 và BE-02. Giữ router Java, chỉ chuyển GENERAL bằng `GENERAL_ONLY`. Kiểm tra trang chat, widget, reload và lỗi mạng. | Đạt AC1–AC4 ở chế độ thử. Các nhánh khác không gọi Python. Tắt cờ cho lượt mới và kiểm tra Java hoạt động lại. |

<a id="be-02"></a>

### Ticket BE-02 · Spring Boot gọi GenerateReply cho nhánh GENERAL

**Mục tiêu.** Khi router Java chọn GENERAL, cho phép cấu hình nơi sinh câu trả lời. Giữ đường Java hiện tại khi chưa bật Python. Khi bật, gọi unary `chatbot.v1.ChatbotService/GenerateReply` với `GENERAL_ONLY`. Spring tiếp tục quản lý lượt, quyền, lịch sử, ghi tin và phát sự kiện.

**Phụ thuộc.** Đối chiếu [BE-01](be-01.md), [RPC-01](../../apps/contracts/proto/chatbot/v1/chatbot.proto) và [PY-01](../../apps/chatbot/README.md#py-01) trên checkout hiện tại. Đọc [hướng dẫn API](../../apps/api/AGENTS.md), [hướng dẫn Python](../../apps/chatbot/AGENTS.md) và [sơ đồ chuyển đổi](architecture-evolution.md#general). Nếu thiếu một phần, ghi rõ phụ thuộc còn thiếu trước khi đề xuất thay đổi.

**Điểm tích hợp cần rà soát**

1. Lần theo `AiReplyWorker → AiChatService.processNext → AiReplyTransactions.claimNext`. Khi nhận được [AiReplyWork](../../apps/api/src/main/java/com/quochuy/ai/chat/model/AiReplyWork.java), transaction nhận việc đã commit. Xác định nơi lấy `attempt` từ `claim` và ID tin từ câu hỏi.
2. [AiResponseRouter](../../apps/api/src/main/java/com/quochuy/ai/chat/service/AiResponseRouter.java) chỉ gọi [GeneralAnswerGenerator](../../apps/api/src/main/java/com/quochuy/ai/general/GeneralAnswerGenerator.java) sau FAQ, cache, BUSINESS và RAG. `GeneralPrompt` thiếu ID và lịch sử có cấu trúc. Đề xuất cách truyền đủ dữ liệu cho adapter và giữ hành vi Java.
3. Kiểm tra [Maven](../../apps/api/pom.xml), stub sinh từ schema chung và [client Python mẫu](../../apps/chatbot/examples/py01_client.py). Đề xuất loại stub, transport, vòng đời channel, giới hạn đồng thời, deadline và cách ánh xạ lỗi. Giải thích lựa chọn dựa trên số worker và thời gian còn lại của lượt. Giá trị thử local và cấu hình triển khai cần được ghi riêng.

**Tiêu chí nghiệm thu phía Spring** · [Chính sách BE-01](requirements.md#be-01-policy) và [hợp đồng GenerateReply](../../docs/contracts/chatbot-v1.md#generate-reply) là căn cứ cho các ca dưới đây.

| Ca cần kiểm tra | Bằng chứng mong đợi |
| --- | --- |
| Cờ chọn Java hoặc Python | Khi cấu hình chọn Java, Spring vẫn chạy được với server Python đã tắt. Khi chọn Python, chỉ GENERAL gọi RPC. FAQ, CACHE, BUSINESS, RAG và chat người với người không gọi RPC này. Dùng dữ liệu giả để kiểm soát kết quả RAG và embedding. |
| Thành công | Server giả nhận đúng UUID tin USER, `attempt`, hội thoại, mã trợ lý, câu hỏi và lịch sử đúng thứ tự. Kiểm tra ID, attempt, nguồn, nội dung và usage khi nhận kết quả. Lưu tối đa một tin AI, ánh xạ `GENERAL` sang `AiAnswerSource.AI`. |
| Lỗi và quá tải | Thử server không sẵn sàng, quá hạn, hủy, vượt giới hạn, nội dung rỗng, sai ID hoặc attempt. Không lưu câu trả lời sai, không tự retry hay gọi bù Java cho cùng lượt. Kiểm tra trạng thái và mã lỗi đã lọc, không làm hỏng lượt mới. |
| RPC chậm, BASE-02 và AC3 | Giữ RPC của M1 ở C1. Sau khi server nhận M1, gửi M2 ở C1 và M3 ở C2. M2 commit được nhưng chờ M1, M3 có thể hoàn tất với worker rảnh. Đo transaction, khóa và connection trong lúc chờ. |
| Kết quả muộn, AC4 | Cho M1 hết lease hoặc làm attempt cũ mất hiệu lực trước khi trả kết quả. Kiểm tra kết quả cũ không thể ghi đè, thứ tự M2 và số tin thực lưu. |
| Tài nguyên và quay lui | Xác minh các lượt dùng lại channel, client đóng channel khi dừng và cờ chọn Java có hiệu lực cho lượt mới. |

**Phạm vi bàn giao.** Kèm test, hướng dẫn cấu hình, lệnh tái hiện và cách quay lui. Ghi rõ ca dùng server gRPC giả, kết quả quan sát được và phần chưa xác minh. Bài kiểm tra React → Spring → tiến trình Python, widget, reload và [WebSocket](../../docs/known-issues.md) thuộc INT-01. Chưa chuyển router sang Python, tích hợp model thật, streaming hoặc queue nhập tài liệu.

## Giai đoạn 3 · Từ model giả đến Gemini

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| LLM-01 | Thêm adapter Gemini, cấu hình qua môi trường, chuyển prompt GENERAL sang Python, chuẩn hóa metadata. | Test giả lập SDK trước. Khi có khóa thử, gọi một câu không nhạy cảm và đối chiếu model thực, latency, token. |
| LLM-02 | Giới hạn đồng thời, xử lý quota, hủy và lỗi chưa rõ kết quả. Kiểm tra retry ở Spring, SDK và Python. | Provider giả đếm số lần gọi. Một timeout không gây gọi bù tự động sang Java. Log không lộ dữ liệu hội thoại. |

## Giai đoạn 4 · Dữ liệu và logic chọn câu trả lời

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| DATA-01 | Chốt DB hoặc schema AI riêng. Kiểm kê bảng, file gốc, quan hệ ID và dữ liệu cần giữ. Tạo migration cho phần AI và diễn tập trên bản sao dev. | Chạy migration trên DB trống và bản sao. Đối chiếu số dòng và quyền. Tài khoản Python không đọc được đơn hàng. |
| PY-02 | Chuyển FAQ, chuẩn hóa tiếng Việt và cache. Gắn phạm vi trợ lý, phiên bản và hạn dùng. Loại câu trả lời cá nhân hoặc phụ thuộc ngữ cảnh. | FAQ ưu tiên hơn cache. Test hai người dùng, hai trợ lý, cache hết hạn. Khi trúng FAQ hoặc cache, số lần gọi provider bằng 0. |
| PY-03 | Dựng router, classifier và prompt builder theo thứ tự đã chốt. Dùng fake cho BUSINESS và RAG trước. | Chạy BASE-01 trực tiếp tại Python. Mỗi câu chỉ chọn một nguồn cuối, ghi nhận nhánh khác Java và lý do. |
| BIZ-01 | Nối một nghiệp vụ mẫu tra cứu đơn hàng với Spring qua `GetOrderContext`. Dùng quyền của người gửi và dữ liệu tối thiểu. | Đạt AC5. Thử đơn đúng chủ, sai chủ, không có đơn và Spring quá hạn. Không suy đoán trạng thái. |

**Điều kiện tích hợp** — Router Python có thể được kiểm thử độc lập. Giữ lưu lượng thực ở chế độ đã xác minh cho tới khi có dữ liệu RAG.

## Giai đoạn 5 · RAG và quyền sở hữu toàn bộ câu trả lời

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| RAG-01 | Chuyển đọc PDF, text, ảnh và chia đoạn. Đối chiếu loại tệp UI cho chọn với extractor thực tế. Quyết định hỗ trợ DOCX hoặc báo rõ chưa hỗ trợ. | Bộ tệp giả có trang rỗng, ảnh, loại sai và file hỏng. Ghi được nguồn, số trang, thứ tự chunk và lỗi hợp lệ. |
| RAG-02 | Tạo embedding theo batch có giới hạn, lưu phiên bản model, số chiều, checksum và chỉ mục pgvector. | Đối chiếu số lần gọi với vòng lặp Java, thử lỗi giữa batch và sai chiều. Không kích hoạt chỉ mục dang dở. |
| RAG-03 | Dựng tìm kiếm vector kết hợp full-text. So sánh thứ hạng với ngưỡng tương đồng thật, thử câu hỏi ngoài phạm vi và lọc quyền tài liệu. | Đạt AC6. Báo cáo số câu lấy đúng tài liệu trong top K và số câu ngoài phạm vi bị nhận nhầm. |
| INT-02 | Chuyển một nhóm hội thoại sang `FULL`. Python sở hữu router và prompt. Diễn tập sao chép dữ liệu, chuyển quyền ghi, đối soát và quay lui. | Chạy AC1–AC6 với cùng bộ dữ liệu. Một lượt chỉ đi qua một router chủ động gọi model. Tài liệu mới không bị bỏ sót khi chuyển. |

**Điều kiện chuyển** — Khi chưa có luồng nhập nền, dùng bản sao dữ liệu tại một thời điểm và tạm dừng nhập trong đợt thử hoặc đồng bộ phần thay đổi trước khi mở rộng. Chưa gỡ mã Java dự phòng.

## Giai đoạn 6 · RabbitMQ và tài liệu nhiều trang

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| MQ-01 | Thiết kế job admin, kho tệp, outbox, exchange, queue, quyền, retry và hàng đợi lỗi. Spring trả 202 và mã job. | Tắt broker sau commit rồi khởi động lại. Lệnh còn phát được. Tài liệu không đi qua queue realtime. |
| MQ-02 | Tạo process worker `aio-pika` dùng lại RAG-01 và RAG-02. Giới hạn số việc đồng thời và phục hồi job dở dang. | Dừng worker giữa chừng và sau commit trước ACK. Phát lại cùng job không tạo bản hoạt động thứ hai. |
| MQ-03 | Phát sự kiện tiến độ và kết quả. Spring cập nhật bản chiếu, React tra cứu trạng thái, thông báo đúng lúc. | Đạt AC7 với tệp nhỏ trước, sau đó dùng PDF thử 500 trang. Tải lại UI, thử checksum sai, sự kiện STARTED đến muộn và job lỗi. |

## Giai đoạn 7 · Streaming và vận hành

| Ticket | Phạm vi | Tiêu chí nghiệm thu |
| --- | --- | --- |
| STREAM-01 | Thêm RPC server streaming từ provider qua Python đến Spring. Đặt thứ tự, giới hạn bộ đệm, hủy và kết quả cuối. | Giả lập người đọc chậm, mẫu bị hủy và provider trả lỗi giữa chừng. Không giữ transaction trong lúc stream. |
| WEB-01 | Phát phần tạm qua WebSocket đúng hội thoại, ghép theo lượt, thay bằng tin đã lưu khi hoàn tất. | Đạt AC8 trên widget lẫn trang chat, thử mất kết nối, nhận lại sự kiện và reload. |
| OPS-01 | Tách image hoặc entry point gRPC/worker, cấu hình Compose nội bộ, health check, CI kiểm tra schema và test. Đo tải, RAM, thời gian chờ, quota và chi phí. | Đạt AC9 trên môi trường thử. So sánh với BASE-02. Ghi rõ ngưỡng chấp nhận, lệnh chạy và rollback thực tế. |
| CLEAN-01 | Sau khi đối soát, ngừng đường AI Java cũ theo từng phần, rà phụ thuộc Spring AI, tác vụ import, cấu hình và quyền truy cập. | Không còn luồng nào cần provider Java. Bảo toàn dữ liệu, lịch sử và kịch bản khôi phục phiên bản trước. |

## Cập nhật trạng thái

Ghi nhận commit hoặc PR, môi trường, lệnh đã chạy, tác động tới dữ liệu và kết quả theo từng tiêu chí. Khi còn thiếu bằng chứng, nêu ca chưa kiểm chứng và rủi ro. Tham chiếu [quy trình bàn giao](../../CONTRIBUTING.md) và [ghi nhận BE-01](be-01.md).
