# Thực hành Python và mô hình ngôn ngữ cùng Demo Store

[Đặc tả](requirements.md) · [Lộ trình triển khai](tasks.md)

**Bài thực hành BE-01** · [Tách transaction khi chờ AI](be-01.md) giải thích luồng cũ ở `5cf98eb`, thứ tự M1/M2, trạng thái và phục hồi. [Chạy từng test bằng PowerShell](be-01.md#powershell) để đối chiếu `CountDownLatch` của Java với `asyncio.Event` ở PY-01.

Các bài dưới đây là lựa chọn học thêm. Chúng có thể chạy độc lập với ứng dụng cửa hàng. Dùng dữ liệu tự viết, dữ liệu tổng hợp hoặc tập văn bản được phép sử dụng. Không dùng hội thoại thật, thông tin khách hàng hay tài liệu nội bộ để huấn luyện thử.

## 1. Từ Java sang Python qua cùng một nghiệp vụ

Python cho phép thực hành cả backend, xử lý tài liệu, truy xuất vector và học máy trong cùng hệ sinh thái. Một số thư viện cung cấp mã nguồn, một số SDK giúp gọi dịch vụ, còn trọng số model có điều kiện sử dụng riêng. Kiểm tra giấy phép của từng thành phần trước khi phân phối.

| Điều đã biết ở Java | Bài thực hành Python | Điểm cần tự kiểm chứng |
| --- | --- | --- |
| Interface và constructor injection | PY-00A dùng `Protocol` và hai provider giả | Có thay được provider bằng một object đúng giao diện mà không buộc kế thừa cùng lớp? |
| DTO, enum | PY-01 tách kiểu dữ liệu nội bộ khỏi message Protobuf | Type hint hỗ trợ phát triển, bước nào thực sự từ chối request rỗng khi chạy? |
| Executor, CompletableFuture | LLM-02 chạy nhiều coroutine có giới hạn | Một SDK đồng bộ chặn event loop như thế nào? Hủy một task có giải phóng tài nguyên không? |
| Transaction MyBatis | DATA-01 mở session theo tác vụ, dùng context manager | Nếu exception xảy ra giữa hai lần ghi, bản ghi nào còn lại và khi nào connection về pool? |
| Iterator và Stream | RAG-01 đọc theo trang, STREAM-01 phát từng phần bằng async generator | Đo mức RAM khi đọc cả tệp và khi xử lý theo từng lô. |
| JUnit và Mockito | BASE-01 chuyển thành fixture và bài test tham số hóa pytest | Dùng cùng input để so sánh Java và Python, giữ test offline chạy được khi provider lỗi. |

## 2. Bài A · So sánh gọi Gemini với chạy Ollama local

**Làm sau LLM-01.** Mục tiêu là thay nơi thực hiện suy luận trong khi giữ nguyên gRPC và hợp đồng provider.

| Mô hình triển khai | Python thực hiện gì? | Nơi tính toán chính |
| --- | --- | --- |
| API do nhà cung cấp vận hành | SDK gửi request mạng, xử lý lỗi và đọc kết quả | Hạ tầng Gemini hoặc OpenAI |
| Model tự host qua Ollama | Adapter gọi [API chat của Ollama](https://docs.ollama.com/api/chat) | Tiến trình Ollama trên máy cá nhân hoặc server tự quản |
| Nạp model thẳng trong process | Dùng thư viện như PyTorch và Transformers để nạp tokenizer, trọng số và thực thi model | CPU hoặc GPU mà process sử dụng được |

Với Ollama local, Python vẫn có thể gọi HTTP trên máy nội bộ. CPU, GPU hoặc cả hai có thể tham gia tùy model và tài nguyên. Xem [cách kiểm tra model nằm trên CPU hay GPU bằng Ollama](https://docs.ollama.com/faq). Máy không có GPU vẫn có thể thử model nhỏ phù hợp RAM. Chưa xác minh cấu hình phần cứng của máy phát triển.

1. Chọn một model nhỏ có giấy phép phù hợp. Ghi tên, phiên bản, mức lượng tử hóa, dung lượng tải và tài nguyên máy. Xác nhận đang sử dụng model local.
2. Soạn 10 câu tiếng Việt tự viết, có câu ngoài phạm vi và câu yêu cầu bịa dữ liệu. Cố định context, giới hạn đầu ra và phiên bản prompt.
3. Thử adapter giả trước, sau đó Ollama và Gemini nếu có quyền gọi. Đo riêng lần nạp đầu, các lần đã nạp, thời gian đến token đầu nếu có streaming, tổng thời gian, RAM/VRAM, lỗi và chi phí.
4. Chấm từng câu theo độ đúng, mức bám tài liệu và cách xử lý khi thiếu dữ kiện. Khi hai provider dùng hai model khác nhau, kết quả phản ánh cả model lẫn hạ tầng. Không dùng chênh lệch này làm benchmark REST với gRPC.

**Sản phẩm học tập** — Một bảng kết quả có thể tái chạy và một quyết định chọn provider theo điều kiện máy, dữ liệu, chất lượng và chi phí. Nạp trọng số có sẵn rồi sinh văn bản là suy luận. Hoạt động này không cập nhật trọng số.

## 3. Bài B · Tự xây bộ phân loại câu hỏi

**Làm sau PY-03.** Đây là bài học máy có phạm vi nhỏ, dùng được cho router.

- Viết các nhóm câu hỏi `POLICY`, `USER_GUIDE`, `FAQ` và `COMMON`. Tách tập huấn luyện, tập chọn cấu hình và tập kiểm tra. Giữ các câu diễn đạt lại từ cùng một mẫu trong cùng tập để tránh rò rỉ.
- So sánh quy tắc hiện tại với một mô hình phân loại văn bản đơn giản dùng TF-IDF và logistic regression. Chỉ học bộ từ vựng trên dữ liệu huấn luyện.
- Ghi ma trận nhầm lẫn, macro-F1 và ví dụ phân loại sai. Thử một ngưỡng trả về `COMMON` khi thiếu tự tin. Chỉ cân nhắc đưa vào router khi đã so sánh với quy tắc trên dữ liệu chưa dùng để huấn luyện.

**Điểm cần giải thích** — Mô hình này học cách chọn nhóm tài liệu. Quyền truy cập tài liệu vẫn do ứng dụng kiểm tra độc lập.

## 4. Bài C · Tự huấn luyện mô hình dự đoán token tiếp theo

**Làm ngoài đường chạy chatbot.** Mục tiêu là hiểu nguyên lý tạo văn bản của một mô hình kiểu GPT với tài nguyên nhỏ. Có thể bắt đầu trên CPU. Phạm vi là mô hình ngôn ngữ nhỏ để học, không đặt mục tiêu đạt chất lượng của một LLM thương mại.

| Bước | Việc thực hành | Bằng chứng đã hiểu |
| --- | --- | --- |
| C1 · Chuẩn bị dữ liệu | Dùng vài truyện ngắn tự viết hoặc mô tả sản phẩm giả. Chuẩn hóa Unicode, tách theo văn bản trước khi cắt cửa sổ. Dùng từng ký tự làm token cho dễ quan sát. | Chuyển một chuỗi tiếng Việt thành ID rồi khôi phục đúng. Có quy ước cho ký tự chưa gặp. |
| C2 · Tạo nhãn | Dịch chuỗi đi một vị trí. Ví dụ với “bàn gỗ”, đầu vào là “bàn g”, đích là “àn gỗ”. | Tự chỉ ra tại mỗi vị trí mô hình cần dự đoán ký tự nào. |
| C3 · Mô hình mốc | Tạo bigram từ tần suất cặp ký tự. Đo loss trên tập giữ lại và sinh thử một đoạn. | Giải thích hạn chế khi chỉ nhìn ký tự ngay trước đó. |
| C4 · Transformer nhỏ | Khởi tạo trọng số ngẫu nhiên. Thử cửa sổ 64 token, embedding 64 chiều, 2 lớp, 2 head. Kết hợp embedding vị trí, causal self-attention, mạng feed-forward và lớp dự đoán từ vựng. Giảm kích thước nếu máy chậm. | Thay token ở tương lai không làm đổi dự đoán tại vị trí trước đó khi đánh giá. |
| C5 · Huấn luyện | Tính cross-entropy, xóa gradient cũ, lan truyền ngược và cập nhật trọng số. Thử học thuộc một batch nhỏ để kiểm tra vòng lặp, sau đó huấn luyện với tập đầy đủ. | So sánh loss train và validation ở nhiều mốc. Giải thích dấu hiệu học thuộc và khi nào nên dừng. |
| C6 · Sinh văn bản | Nạp lại checkpoint và tokenizer. Lấy phân phối xác suất token kế tiếp, chọn một token, nối vào ngữ cảnh rồi lặp. Thử hai mức temperature. | Có mẫu đầu ra trước và sau huấn luyện, số tham số, thời gian, seed, thiết bị và loss so với bigram. |

Đọc [Causal language modeling của Hugging Face](https://huggingface.co/docs/transformers/tasks/language_modeling) để hiểu mục tiêu dự đoán token kế tiếp và [vòng lặp tối ưu trong PyTorch](https://docs.pytorch.org/tutorials/beginner/basics/optimization_tutorial.html) để theo dõi gradient và cập nhật trọng số.

**Câu hỏi tổng kết** — Vì sao thêm PDF vào RAG có thể thay đổi câu trả lời dù trọng số model vẫn giữ nguyên? Khi nào nên cải thiện retrieval, khi nào nên thử tinh chỉnh model? Hãy minh họa bằng một câu bị chọn sai tài liệu và một câu được cung cấp đúng dữ kiện nhưng diễn đạt sai yêu cầu.

## 5. Bằng chứng cho hồ sơ dự án

Sau mỗi bài, lưu một báo cáo ngắn có điều kiện chạy, phiên bản, số đo thật, một lỗi đã tái hiện và cách khắc phục. Phân biệt kết quả từ model giả, API thật và model local. Một ví dụ phỏng vấn có thể trình bày trọn vẹn là cách bạn phát hiện M2 phải chờ M1, thiết kế lại transaction và đo lại sau khi chuyển sang gRPC.
