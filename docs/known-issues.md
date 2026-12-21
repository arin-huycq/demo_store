# Vấn đề đã biết

## Badge giỏ hàng hiển thị 3 trong khi trang giỏ hiển thị 1

1. Dùng tài khoản thử có tổng `cart_items.amount` bằng `1` trong giỏ `ACTIVE` và bằng `2` trong giỏ `LOCKED` trên PostgreSQL.
2. Đăng nhập bằng tài khoản đó, mở `/cart` và tải lại trang.
3. So sánh badge giỏ hàng trên thanh điều hướng với số lượng trên trang giỏ. Hiện badge hiển thị `3` và trang giỏ hiển thị `1`.

**Kỳ vọng** là badge hiển thị `1`, tính theo số lượng trong giỏ `ACTIVE`.

Khi đối chiếu API, `GET /api/backend/cart/count` dùng `countItemsByUsername` để cộng số lượng theo người dùng trên mọi trạng thái giỏ. `GET /api/backend/cart/details` dùng `fetchCartByUser`, có lọc theo `ACTIVE`. [CartMapper.xml](../apps/api/src/main/resources/mapper/CartMapper.xml)

## Stripe chưa kiểm thử end-to-end

Luồng Stripe chưa được kiểm thử end-to-end do thiếu cấu hình Stripe ở môi trường thử. Cần cấu hình `VITE_STRIPE_PUBLISHABLE_KEY` cho web, `STRIPE_SECRET_KEY` và `STRIPE_WEBHOOK_SECRET` cho API để kiểm tra thanh toán và webhook.

Nguyên nhân giỏ ở trạng thái `LOCKED` trong ca này vẫn chưa được xác minh.

## Chat AI cần kiểm tra ranh giới transaction khi gọi LLM

Công việc tiếp theo là lần theo `AiChatService.generateReply` từ lúc khóa hội thoại, qua lời gọi LLM trong router, tới lúc lưu phản hồi. Xác minh transaction và khóa hàng có còn mở trong lúc chờ LLM hay không. [AiChatService.java](../apps/api/src/main/java/com/quochuy/ai/chat/service/AiChatService.java)
