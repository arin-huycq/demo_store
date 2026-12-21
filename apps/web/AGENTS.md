# Web · React, TypeScript và Vite

Áp dụng [quy ước chung](../../AGENTS.md). Các đường dẫn mã dưới đây tính từ `apps/web`. Bắt đầu từ [src/main.tsx](src/main.tsx) và [src/App.tsx](src/App.tsx). Bản React hiện hành dùng React Router và TanStack Query. Thư mục `apps/web-nextjs-backup` chỉ dùng khi cần so sánh bản cũ.

## Chọn điểm bắt đầu

| Công việc | File cần xem |
| --- | --- |
| Phiên, đăng nhập, trang yêu cầu quyền | [auth.tsx](src/auth.tsx) và [api.ts](src/api.ts). Helper `api` tự thêm `/api/backend`, gửi cookie và xử lý refresh. |
| Danh mục, đánh giá, quản trị | [catalog.tsx](src/catalog.tsx), [reviews.tsx](src/reviews.tsx) và [admin.tsx](src/admin.tsx). |
| Badge giỏ, chi tiết và tạo đơn | [cart.tsx](src/cart.tsx) có hai query riêng cho `/cart/count` và `/cart/details`. Navbar trong `App.tsx` dùng `useCartCount`. |
| Checkout và lịch sử đơn | [orders.tsx](src/orders.tsx). Kiểm tra `orderId`, `cartId` và sự hiện diện của `VITE_STRIPE_PUBLISHABLE_KEY` theo [runbook Stripe](../../docs/runbooks/stripe-local.md). |
| Chat và thông báo | [chat.tsx](src/chat.tsx), [notifications.tsx](src/notifications.tsx) và [realtime.tsx](src/realtime.tsx) cho SockJS/STOMP qua `/ws`. |
| Proxy, upload và callback | [vite.config.ts](vite.config.ts) định tuyến tới Spring. [store-middleware.ts](server/store-middleware.ts) xử lý logout, ảnh sản phẩm và callback cập nhật sản phẩm. |

## Khi sửa giao diện

- Giữ kiểu TypeScript theo [tsconfig.json](tsconfig.json), dùng helper và query hiện có. Kiểm tra trạng thái đang tải, lỗi và dữ liệu rỗng. Sau thao tác ghi, làm mới các query bị ảnh hưởng như `useCartChanged` làm với giỏ và badge.
- Khi hai màn hình lệch dữ liệu, so sánh response trong cùng phiên. Đối chiếu [API](../api/AGENTS.md) trước khi đổi payload, mã HTTP hoặc cách tính. Giữ bí mật máy chủ ngoài mã trình duyệt và biến `VITE_*`.
- Với chat, phân biệt trang chat và widget. Khi đổi luồng tin, thử gửi, nhận một câu trả lời và tải lại lịch sử. Thử thêm chat người với người nếu dùng chung component.

## Kiểm tra

Khi đổi mã web, chạy hai lệnh web trong [bảng build và test](../../AGENTS.md#build-và-kiểm-thử) từ `apps/web`. Khi đổi UI, ghi route, thao tác và kết quả quan sát. Có thể chạy `npm.cmd run preview` sau khi build, với cổng khác hoặc sau khi dừng phiên dev của mình vì cả hai mặc định dùng cổng 3000. Xem [các script](package.json).
