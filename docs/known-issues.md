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

## Chat AI đã kiểm tra ranh giới transaction với router giả

Ở `5cf98eb`, `AiChatService.generateReply` giữ transaction qua lời gọi model. Sau khi tách transaction trong [BE-01](../specs/chatbot-python/be-01.md), [ca router chậm](../specs/chatbot-python/be-01.md#powershell) đã đạt trên PostgreSQL thử ngày 22/12/2026. Khi M1 còn chờ, Hikari báo 0 connection bận tại thời điểm kiểm tra, M2 commit được và hội thoại khác hoàn tất. Cần kiểm tra lại khi tích hợp gRPC và đo riêng với provider thật.
