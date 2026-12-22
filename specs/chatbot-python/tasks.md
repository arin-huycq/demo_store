# Lộ trình triển khai và học Python

[Đặc tả và tiêu chí AC1–AC9](requirements.md) · [Hợp đồng v1](../../docs/contracts/chatbot-v1.md) · [Bài thực hành AI](learning.md)

**Tiến độ** — PY-00 đến PY-01 có mã ở `5cf98eb`. [BE-01](be-01.md) đã hoàn thành với 19/19 ca kiểm thử đạt. BE-02 và INT-01 chưa triển khai. Các ca BASE-01 và BASE-02 cần số liệu riêng trước khi kết luận về hiệu năng.

Mỗi dòng là một đơn vị có thể giao riêng. Thứ tự mặc định đi từ trên xuống. Cột cuối mô tả bằng chứng để đánh dấu hoàn thành. Cuối mỗi task ghi lại cách chạy, kết quả, dữ liệu giả hay thật, phần chưa xác minh và một điều bạn giải thích được bằng lời của mình.

## Giai đoạn 0 · Hiểu hệ thống Java trước khi chuyển

| Task | Việc cần làm | Kiến thức cần nắm | Tự kiểm tra |
| --- | --- | --- | --- |
| BASE-01 | Lập bộ câu hỏi giả cho FAQ, cache, BUSINESS có và thiếu dữ kiện, RAG đúng và sai nhóm, GENERAL, chat người với người. Ghi nguồn, số lần gọi model, độ trễ và nội dung kỳ vọng. | Đọc luồng cũ, thiết kế fixture, phân biệt test hành vi và test câu chữ. | Có ca cố định cho mỗi nhánh. Ghi rõ BUSINESS hiện cần giả lập dữ kiện. Có câu không liên quan dù DB có vector. |
| BASE-02 | Dùng PostgreSQL dev và model giả có thể tạm dừng. Gửi M1, M2 cùng hội thoại và một tin ở hội thoại khác. Ghi thời điểm commit, khóa, transaction và số connection bận. | Phân biệt thread, connection pool, transaction và row lock. | Có bảng đo trước thay đổi. Phân biệt chờ khóa với chờ mượn connection. Giữ nguyên kịch bản để chạy lại ở BE-02. |

**Bài tự giải thích** — Tại sao request gửi M1 đã trả HTTP 200 mà M2 vẫn có thể phải chờ? Dùng số liệu đo được để trả lời.

## Giai đoạn 1 · Python tối thiểu và hợp đồng chung

| Task | Việc cần làm | Kiến thức Python | Tự kiểm tra |
| --- | --- | --- | --- |
| PY-00 | Dựng package trong `apps/chatbot` bằng uv, tách cấu hình, mã nguồn và test. Chọn phiên bản Python tương thích các dependency. | Môi trường ảo, `pyproject.toml`, import, type hints, pytest. | Từ môi trường sạch có thể cài theo lockfile, import package và chạy test không cần khóa thật. |
| PY-00A | Viết nghiệp vụ GENERAL thuần Python với provider giả trả câu cố định, chậm, rỗng hoặc phát sinh lỗi. Chưa cần mạng hoặc DB. | Dataclass, `Protocol`, constructor injection, exception, coroutine và fixture. | Đổi provider bằng cách truyền dependency. Có test thành công, nội dung rỗng và hủy tác vụ. |
| RPC-01 | Định nghĩa hợp đồng unary theo mục 2 của hợp đồng v1. Sinh mã Java và Python từ cùng schema. | Protobuf, field number, enum, presence, code generation. | Java và Python đọc lại cùng mẫu tiếng Việt. Phân biệt số token bằng 0 với số token bị thiếu. |
| PY-01 | Dựng server `grpc.aio` gọi nghiệp vụ PY-00A. Kiểm tra request, ánh xạ lỗi, xử lý deadline và dừng server có kiểm soát. | Event loop, `async/await`, cancellation, interceptor và async test. | Client thử nhận đúng ID, attempt, source và usage. Một RPC chậm không làm dừng một RPC độc lập. |

**Mốc chạy được** — Gọi Python gRPC bằng client thử, chưa cần khởi động Spring, RabbitMQ hay Gemini. Tự giải thích vì sao một hàm có `async def` vẫn có thể chặn event loop.

## Giai đoạn 2 · Nối Spring với Python mà không giữ khóa

**BE-01** · [Kết quả và hướng dẫn kiểm chứng](be-01.md#powershell). Ngày 22/12/2026, cả 5 unit test và 14 ca tích hợp PostgreSQL đều đạt. Khi router Java giả giữ M1, M2 vẫn lưu được và chờ đến lượt xử lý.

| Task | Việc cần làm | Kiến thức tích hợp | Tự kiểm tra |
| --- | --- | --- | --- |
| BE-01 | Tạo cơ chế lưu lượt AI cùng tin người dùng. Chọn thứ tự theo hội thoại, trạng thái lỗi và cách phục hồi khi worker chết. Tách transaction nhận việc, chờ bên ngoài và ghi kết quả. | Idempotency, ràng buộc unique, kiểm tra phiên bản, xử lý race. | Gửi trùng cùng tin chỉ tạo một yêu cầu. Khi restart sau commit, lượt chờ vẫn được tìm thấy. Tin AI và chat người với người không tạo lượt. |
| BE-02 | Thêm client gRPC dùng lại channel, giới hạn đồng thời, deadline và cờ chọn GENERAL Java hoặc Python. Truyền tin đích và lịch sử đến adapter thay vì chỉ truyền `GeneralPrompt`. | RPC bất đồng bộ, ánh xạ DTO, ranh giới transaction hai phía. | Chạy lại BASE-02 với server giả. M2 commit được khi M1 còn chờ. Kết quả cũ không thể hoàn tất lần mới. Đối chiếu AC3 và AC4. |
| INT-01 | Nối PY-01 và BE-02. Giữ router Java, chỉ chuyển GENERAL bằng `GENERAL_ONLY`. Kiểm tra trang chat, widget, reload và lỗi mạng. | Contract test, log theo request ID, test qua nhiều tiến trình. | Đạt AC1–AC4 ở chế độ thử. Các nhánh khác không gọi Python. Tắt cờ cho lượt mới và kiểm tra Java hoạt động lại. |

**Chú ý khi thử** — Dùng mã trợ lý hoặc bộ dữ liệu cố định để tạo ca GENERAL thật sự. Nếu RAG đã chọn một đoạn, Python chưa có cơ hội nhận RPC ở giai đoạn này.

## Giai đoạn 3 · Từ model giả đến Gemini

| Task | Việc cần làm | Kiến thức Python | Tự kiểm tra |
| --- | --- | --- | --- |
| LLM-01 | Thêm adapter Gemini, cấu hình qua môi trường, chuyển prompt GENERAL sang Python, chuẩn hóa metadata. | SDK bất đồng bộ, quản lý client, context manager, timeout. | Test giả lập SDK trước. Khi có khóa thử, gọi một câu không nhạy cảm và đối chiếu model thực, latency, token. |
| LLM-02 | Giới hạn đồng thời, xử lý quota, hủy và lỗi chưa rõ kết quả. Kiểm tra retry ở Spring, SDK và Python. | Semaphore, exception mapping, mock, log có cấu trúc. | Provider giả đếm số lần gọi. Một timeout không gây gọi bù tự động sang Java. Log không lộ dữ liệu hội thoại. |

**Bài thực hành tùy chọn** — Thay adapter Gemini bằng [Ollama](learning.md) và dùng lại bộ test. Ghi thời gian khởi động nguội và thời gian trả lời sau khi model đã được nạp.

## Giai đoạn 4 · Dữ liệu và logic chọn câu trả lời

| Task | Việc cần làm | Kiến thức Python | Tự kiểm tra |
| --- | --- | --- | --- |
| DATA-01 | Chốt DB hoặc schema AI riêng. Kiểm kê bảng, file gốc, quan hệ ID và dữ liệu cần giữ. Tạo migration cho phần AI và diễn tập trên bản sao dev. | SQLAlchemy, Alembic, session theo tác vụ, transaction ngắn. | Chạy migration trên DB trống và bản sao. Đối chiếu số dòng và quyền. Tài khoản Python không đọc được đơn hàng. |
| PY-02 | Chuyển FAQ, chuẩn hóa tiếng Việt và cache. Gắn phạm vi trợ lý, phiên bản và hạn dùng. Loại câu trả lời cá nhân hoặc phụ thuộc ngữ cảnh. | Repository, chuỗi Unicode, parametrized tests, đồng thời khi ghi cache. | FAQ ưu tiên hơn cache. Test hai người dùng, hai trợ lý, cache hết hạn. Khi trúng FAQ hoặc cache, số lần gọi provider bằng 0. |
| PY-03 | Dựng router, classifier và prompt builder theo thứ tự đã chốt. Dùng fake cho BUSINESS và RAG trước. | Enum, composition, interface, kiểm thử từng nhánh. | Chạy BASE-01 trực tiếp tại Python. Mỗi câu chỉ chọn một nguồn cuối, ghi nhận nhánh khác Java và lý do. |
| BIZ-01 | Nối một nghiệp vụ mẫu tra cứu đơn hàng với Spring qua `GetOrderContext`. Dùng quyền của người gửi và dữ liệu tối thiểu. | gRPC client Python, truyền deadline, xác thực service. | Đạt AC5. Thử đơn đúng chủ, sai chủ, không có đơn và Spring quá hạn. Không suy đoán trạng thái. |

**Mốc chạy được** — Router Python có thể được kiểm thử độc lập. Giữ lưu lượng thực ở chế độ đã xác minh cho tới khi có dữ liệu RAG.

## Giai đoạn 5 · RAG và quyền sở hữu toàn bộ câu trả lời

| Task | Việc cần làm | Kiến thức Python | Tự kiểm tra |
| --- | --- | --- | --- |
| RAG-01 | Chuyển đọc PDF, text, ảnh và chia đoạn. Đối chiếu loại tệp UI cho chọn với extractor thực tế. Quyết định hỗ trợ DOCX hoặc báo rõ chưa hỗ trợ. | I/O, generator, xử lý file, tách việc CPU khỏi event loop. | Bộ tệp giả có trang rỗng, ảnh, loại sai và file hỏng. Ghi được nguồn, số trang, thứ tự chunk và lỗi hợp lệ. |
| RAG-02 | Tạo embedding theo batch có giới hạn, lưu phiên bản model, số chiều, checksum và chỉ mục pgvector. | Xử lý lô, giới hạn bộ nhớ, retry theo lô, SQLAlchemy và pgvector. | Đối chiếu số lần gọi với vòng lặp Java, thử lỗi giữa batch và sai chiều. Không kích hoạt chỉ mục dang dở. |
| RAG-03 | Dựng tìm kiếm vector kết hợp full-text. So sánh thứ hạng với ngưỡng tương đồng thật, thử câu hỏi ngoài phạm vi và lọc quyền tài liệu. | Tính điểm, đánh giá retrieval, precision và recall trên tập gán nhãn. | Đạt AC6. Báo cáo số câu lấy đúng tài liệu trong top K và số câu ngoài phạm vi bị nhận nhầm. |
| INT-02 | Chuyển một nhóm hội thoại sang `FULL`. Python sở hữu router và prompt. Diễn tập sao chép dữ liệu, chuyển quyền ghi, đối soát và quay lui. | Migration có kiểm soát, so sánh hành vi và chi phí. | Chạy AC1–AC6 với cùng bộ dữ liệu. Một lượt chỉ đi qua một router chủ động gọi model. Tài liệu mới không bị bỏ sót khi chuyển. |

**Điều kiện chuyển** — Khi chưa có luồng nhập nền, dùng bản sao dữ liệu tại một thời điểm và tạm dừng nhập trong đợt thử hoặc đồng bộ phần thay đổi trước khi mở rộng. Chưa gỡ mã Java dự phòng.

## Giai đoạn 6 · RabbitMQ và tài liệu nhiều trang

| Task | Việc cần làm | Kiến thức Python và hệ thống | Tự kiểm tra |
| --- | --- | --- | --- |
| MQ-01 | Thiết kế job admin, kho tệp, outbox, exchange, queue, quyền, retry và hàng đợi lỗi. Spring trả 202 và mã job. | Phân biệt command, event, publisher confirm và consumer ACK. | Tắt broker sau commit rồi khởi động lại. Lệnh còn phát được. Tài liệu không đi qua queue realtime. |
| MQ-02 | Tạo process worker `aio-pika` dùng lại RAG-01 và RAG-02. Giới hạn số việc đồng thời và phục hồi job dở dang. | Consumer bất đồng bộ, prefetch, idempotency, checkpoint, shutdown. | Dừng worker giữa chừng và sau commit trước ACK. Phát lại cùng job không tạo bản hoạt động thứ hai. |
| MQ-03 | Phát sự kiện tiến độ và kết quả. Spring cập nhật bản chiếu, React tra cứu trạng thái, thông báo đúng lúc. | Eventual consistency, sự kiện trùng và sai thứ tự. | Đạt AC7 với tệp nhỏ trước, sau đó dùng PDF thử 500 trang. Tải lại UI, thử checksum sai, sự kiện STARTED đến muộn và job lỗi. |

**Bài tự giải thích** — Nêu ai chịu trách nhiệm phục hồi nếu broker đã nhận lệnh nhưng worker chưa đọc, và nếu worker đã commit nhưng ACK bị mất.

## Giai đoạn 7 · Streaming và vận hành

| Task | Việc cần làm | Kiến thức Python và hệ thống | Tự kiểm tra |
| --- | --- | --- | --- |
| STREAM-01 | Thêm RPC server streaming từ provider qua Python đến Spring. Đặt thứ tự, giới hạn bộ đệm, hủy và kết quả cuối. | Async generator, flow control và giải phóng tài nguyên. | Giả lập người đọc chậm, mẫu bị hủy và provider trả lỗi giữa chừng. Không giữ transaction trong lúc stream. |
| WEB-01 | Phát phần tạm qua WebSocket đúng hội thoại, ghép theo lượt, thay bằng tin đã lưu khi hoàn tất. | Đồng bộ trạng thái UI với kết quả stream. | Đạt AC8 trên widget lẫn trang chat, thử mất kết nối, nhận lại sự kiện và reload. |
| OPS-01 | Tách image hoặc entry point gRPC/worker, cấu hình Compose nội bộ, health check, CI kiểm tra schema và test. Đo tải, RAM, thời gian chờ, quota và chi phí. | Đóng gói Python, quan sát hệ thống, môi trường và secrets. | Đạt AC9 trên môi trường thử. So sánh với BASE-02. Ghi rõ ngưỡng chấp nhận, lệnh chạy và rollback thực tế. |
| CLEAN-01 | Sau khi đối soát, ngừng đường AI Java cũ theo từng phần, rà phụ thuộc Spring AI, tác vụ import, cấu hình và quyền truy cập. | Quản lý vòng đời hợp đồng và loại bỏ dependency. | Không còn luồng nào cần provider Java. Bảo toàn dữ liệu, lịch sử và kịch bản khôi phục phiên bản trước. |

## Mẫu ghi kết quả một task

- **Task và mục tiêu** — Mình muốn chứng minh điều gì?
- **Bằng chứng** — Lệnh đã chạy, dữ liệu thử đã lọc, kết quả quan sát và tiêu chí AC tương ứng.
- **Lỗi đã thử** — Mình chủ động gây lỗi nào, service nào chịu trách nhiệm phục hồi?
- **Kiến thức Python** — Khái niệm nào có tương đương bên Java, điểm nào hoạt động khác?
- **Giới hạn** — Mục chưa kiểm tra, cách quay lui và điều kiện để làm task tiếp theo.

Gợi ý giao bài đầu tiên sau khi có bộ mẫu Java — “Thực hiện riêng PY-00 trong `apps/chatbot`. Giải thích cách tổ chức package và môi trường Python, cho tôi xem test chạy từ môi trường sạch. Chưa tích hợp gRPC hay Gemini.”
