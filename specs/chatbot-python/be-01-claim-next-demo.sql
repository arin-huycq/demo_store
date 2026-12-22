-- PostgreSQL | BE-01 | Thực hành chọn M3 trước M2
-- Dùng một tab SQL mới trên bản sao dev có schema chat và ít nhất một user thử.
-- Chạy từng khối trong cùng kết nối. Chạy cả file sẽ kết thúc bằng ROLLBACK.
-- Không COMMIT. Worker ở kết nối khác sẽ không thấy các dòng chưa commit.

-- 1. Tạo hai hội thoại, ba tin USER và ba yêu cầu AI.
BEGIN;

-- Bảng tạm chỉ dùng để đối chiếu nhãn trong hình với UUID của lần chạy này.
CREATE TEMP TABLE be01_mau (
    turn_no         bigint PRIMARY KEY,
    c               text NOT NULL,
    m               text NOT NULL,
    conversation_id uuid NOT NULL,
    sender_user_id  uuid NOT NULL,
    content         text NOT NULL,
    message_id      uuid NOT NULL DEFAULT gen_random_uuid()
) ON COMMIT DROP;

DO $demo$
DECLARE
    c1 uuid := gen_random_uuid();
    c2 uuid := gen_random_uuid();
    user_1 uuid;
    user_2 uuid;
BEGIN
    -- Chỉ đọc ID trên DB dev. Nếu có một user, dùng chung cho hai hội thoại.
    SELECT user_id INTO user_1 FROM users ORDER BY user_id LIMIT 1;
    SELECT user_id INTO user_2 FROM users ORDER BY user_id LIMIT 1 OFFSET 1;
    IF user_1 IS NULL THEN
        RAISE EXCEPTION 'Cần ít nhất một user thử trong users. Chạy ROLLBACK trước khi thử lại.';
    END IF;

    INSERT INTO pg_temp.be01_mau (turn_no, c, m, conversation_id, sender_user_id, content)
    VALUES
        (1, 'C1', 'M1', c1, user_1, 'Gỗ sồi là gì?'),
        (2, 'C1', 'M2', c1, user_1, 'Giá bao nhiêu?'),
        (3, 'C2', 'M3', c2, COALESCE(user_2, user_1), 'Cửa hàng ở đâu?');
END;
$demo$;

INSERT INTO conversations (conversation_id, type, assistant_code)
SELECT DISTINCT conversation_id, 'USER_AI', 'general'
FROM pg_temp.be01_mau;

INSERT INTO conversation_participants (conversation_id, user_id)
SELECT DISTINCT conversation_id, sender_user_id
FROM pg_temp.be01_mau;

INSERT INTO messages (message_id, conversation_id, sender_user_id, sender_type,
                      client_message_id, content, status, created_at)
SELECT message_id, conversation_id, sender_user_id, 'USER',
       message_id::text, content, 'SENT', now() - (3 - turn_no) * interval '1 second'
FROM pg_temp.be01_mau;

-- Riêng bài tập này đặt turn_no = 1, 2, 3 trong hai hội thoại mới để khớp ảnh.
-- OVERRIDING SYSTEM VALUE không lấy số từ sequence. Ứng dụng vẫn để DB tự cấp số.
INSERT INTO ai_reply_requests (user_message_id, conversation_id, turn_no, status, attempt, lease_until)
OVERRIDING SYSTEM VALUE
SELECT message_id, conversation_id, turn_no,
       CASE WHEN m = 'M1' THEN 'PROCESSING' ELSE 'PENDING' END,
       CASE WHEN m = 'M1' THEN 1 ELSE 0 END,
       CASE WHEN m = 'M1' THEN clock_timestamp() + interval '120 seconds' END
FROM pg_temp.be01_mau;

-- 2. Xem đúng ba dòng như hình. Muốn xem UUID thì chạy SELECT * FROM pg_temp.be01_mau;
SELECT r.turn_no, d.c AS conversation_id, d.m AS user_message_id, r.status
FROM ai_reply_requests r
JOIN pg_temp.be01_mau d ON d.message_id = r.user_message_id
ORDER BY r.turn_no;

-- 3. Phần chọn ứng viên của claimNext. JOIN giới hạn bài tập vào ba tin vừa thêm.
-- Kỳ vọng lần đầu là M3. M2 còn phải đợi M1 trong C1.
-- Chỉ SELECT và khóa ứng viên trong transaction này, chưa đổi trạng thái M3.
SELECT r.turn_no, d.c AS conversation_id, d.m AS user_message_id, r.status
FROM ai_reply_requests r
JOIN pg_temp.be01_mau d ON d.message_id = r.user_message_id
WHERE r.status = 'PENDING'
  AND NOT EXISTS (
      SELECT 1
      FROM ai_reply_requests earlier
      WHERE earlier.conversation_id = r.conversation_id
        AND earlier.turn_no < r.turn_no
        AND earlier.status IN ('PENDING', 'PROCESSING')
  )
ORDER BY r.turn_no
LIMIT 1
FOR UPDATE OF r SKIP LOCKED;

-- 4. Tùy chọn. Giả lập M1 lỗi để kết thúc lượt mà không cần tạo câu trả lời A1.
-- Chạy lại khối 3 sẽ thấy M2. M2 và M3 đều hợp lệ, M2 có turn_no nhỏ hơn.
-- Chỉ chờ 120 giây sẽ không tự đổi trạng thái vì worker không thấy dữ liệu này.
UPDATE ai_reply_requests r
SET status = 'FAILED', error_code = 'ROUTING_FAILED',
    lease_until = NULL, updated_at = clock_timestamp()
FROM pg_temp.be01_mau d
WHERE d.message_id = r.user_message_id AND d.m = 'M1' AND r.status = 'PROCESSING';

-- 5. Hoàn tác toàn bộ bài tập, kể cả khi gặp lỗi giữa chừng.
ROLLBACK;
