# Chạy Stripe Embedded Checkout trên máy local

Áp dụng cho `apps/web` dùng React/Vite và `apps/api` dùng Spring Boot. Các lệnh dưới đây dùng PowerShell trên Windows. Mỗi cửa sổ mở từ gốc `demo_store`. Web và API chạy trên máy bạn, Stripe xử lý giao dịch trong sandbox qua Internet. Stripe CLI chuyển webhook về Spring.

## Kiểm tra trước khi chạy

- Chuẩn bị JDK 17, Node.js theo `apps/web/package.json`, PostgreSQL có schema Store, Redis, cấu hình RabbitMQ và một tài khoản dev đăng nhập được theo [README](../../README.md#local-development). Dùng DB thử riêng vì bấm **Thanh toán** có thể tạo đơn và khóa giỏ nguồn ngay trước khi form Stripe hiện ra.
- Chọn một Stripe Sandbox cho cả khóa web, khóa backend và phiên Stripe CLI. Trong Dashboard của sandbox, mở trang API keys. Chỉ đưa publishable key vào Vite. Secret key và webhook signing secret thuộc tiến trình Spring. [Khóa Stripe](https://docs.stripe.com/keys)
- Bản Next.js cũ đọc `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`. React hiện đọc `VITE_STRIPE_PUBLISHABLE_KEY` ở [orders.tsx](../../apps/web/src/orders.tsx). Sau khi đổi biến, khởi động lại Vite. Nếu dùng preview, build lại trước. [Vite và biến môi trường](https://vite.dev/guide/env-and-mode)

## 1. Mở Stripe CLI ở cửa sổ A

Chạy `stripe --version`. Nếu CLI chưa được cài, xem [hướng dẫn Stripe CLI](https://docs.stripe.com/stripe-cli/use-cli). Dùng `stripe login` cho lần đầu hoặc khi cần xác thực lại. Chọn đúng tài khoản và sandbox trong trình duyệt.

```powershell
stripe listen --events checkout.session.completed --forward-to http://127.0.0.1:8080/api/backend/payment/webhook
```

Giữ cửa sổ A chạy. Khi hiện `Ready!`, lấy signing secret do lệnh này cấp để nhập ở cửa sổ B. Secret của endpoint đăng ký trên Dashboard thuộc một đích khác. [Stripe listen](https://docs.stripe.com/cli/listen) · [Xác minh chữ ký](https://docs.stripe.com/webhooks/signature)

## 2. Khởi động Spring Boot ở cửa sổ B

Đặt các biến kết nối PostgreSQL và Redis như trong README ở chính cửa sổ này. Nếu API đang chạy từ IDE, có thể đặt ba biến dưới đây trong cấu hình chạy local của IDE và khởi động lại tiến trình đó. Chọn một cách chạy API để tránh trùng cổng.

```powershell
Set-Location apps/api
$env:FRONTEND_URL = 'http://localhost:3000'
$env:STRIPE_SECRET_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Stripe sandbox secret key' -AsSecureString)).Password
$env:STRIPE_WEBHOOK_SECRET = [System.Net.NetworkCredential]::new('', (Read-Host 'Signing secret tu cua so A' -AsSecureString)).Password
.\mvnw.cmd '-Dspring-boot.run.profiles=dev' spring-boot:run
```

Hai lệnh nhập ẩn giúp giữ khóa khỏi lịch sử câu lệnh. Spring lấy cấu hình từ môi trường của tiến trình. Dùng cùng địa chỉ web `http://localhost:3000` khi đăng nhập và khi Stripe chuyển hướng về trang đơn hàng.

## 3. Khởi động React/Vite ở cửa sổ C

Nếu đây là lần đầu cài dependency, chạy `npm.cmd ci` trong `apps/web` trước khi chạy dev.

```powershell
Set-Location apps/web
$env:VITE_STRIPE_PUBLISHABLE_KEY = Read-Host 'Stripe sandbox publishable key'
npm.cmd run dev
```

Để dùng qua nhiều phiên, có thể đặt riêng biến công khai này trong `apps/web/.env.local` theo [file mẫu](../../apps/web/.env.example). Vite mặc định dùng cổng 3000 và proxy đến `http://127.0.0.1:8080`. Nếu đổi cổng, đồng bộ `STORE_PORT`, `FRONTEND_URL`, `STORE_BACKEND_URL` và đích của Stripe CLI theo tiến trình thực tế.

## 4. Kiểm tra một giao dịch sandbox

1. Mở [Demo Store local](http://localhost:3000), đăng nhập bằng tài khoản thử. Mở DevTools → Network và bật **Preserve log**. Dùng tài khoản chưa có đơn `PENDING` nếu cần tạo giao dịch mới. Store có thể trả lại đơn đang chờ của cùng người dùng.
2. Thêm sản phẩm vào giỏ và bấm **Thanh toán**. Kiểm tra `POST /api/backend/order/create` trả về `orderId`, `cartId` rồi trình duyệt tới `/checkout` với hai tham số đó.
3. Kiểm tra `POST /api/backend/payment/create-session` trả 200 và có `clientSecret`. Khi form Stripe xuất hiện, đối chiếu tổng tiền và tiền tệ với đơn Store. Ghi riêng bất kỳ chênh lệch nào theo [AC3](../../specs/stripe-local/requirements.md).
4. Chỉ trong sandbox, chọn thanh toán thẻ, dùng thẻ Visa thử `4242 4242 4242 4242`, tháng/năm tương lai và CVC ba chữ số. Dùng dữ liệu giả cho các trường khác được yêu cầu. [Thẻ thử của Stripe](https://docs.stripe.com/testing)
5. Quan sát hai kết quả độc lập. Cửa sổ A cần báo `checkout.session.completed` và HTTP 200 từ webhook. Trình duyệt cần về `/orders?session_id=…`, gọi `GET /api/backend/payment/verify?sessionId=…` và `GET /api/backend/orders/is-paid`. Xác nhận đúng đơn có trong danh sách sau khi tải lại. Trang báo thành công chưa đủ để kết luận webhook đã chạy.

## 5. Khoanh vùng theo bước lỗi đầu tiên

| Dấu hiệu | Kiểm tra tiếp |
| --- | --- |
| “Thiếu thông tin đơn hàng” | Đi từ `/cart` và xem hai trường trong response tạo đơn. Mở riêng `/checkout` sẽ thiếu tham số. |
| “Thanh toán cần khóa công khai Stripe…” | Kiểm tra tên biến Vite trong đúng terminal, thư mục web và lần khởi động hoặc build gần nhất. Component dừng trước `create-session`. |
| `create-session` trả 401 hoặc 403 | Kiểm tra đăng nhập trên cùng origin và trạng thái phiên. |
| `create-session` trả 5xx | Kiểm tra log Spring đã che thông tin nhạy cảm. Xác nhận đơn đang chờ có dòng hàng, khóa API thuộc sandbox và phiên Stripe cũ nếu có thuộc cùng sandbox. |
| Form hiện nhưng CLI im lặng | Kiểm tra đã hoàn tất thanh toán thử, CLI còn chạy và theo dõi đúng sandbox, đúng loại sự kiện. |
| Webhook trả 400 với `Invalid signature` | Đặt lại `STRIPE_WEBHOOK_SECRET` từ cửa sổ A trong tiến trình Spring và khởi động lại API. |
| Đơn đã trả tiền nhưng giỏ bất thường | Ghi thứ tự webhook và verify, trạng thái đơn và giỏ nguồn. Hai nhánh hiện xử lý giỏ khác nhau. Xem [câu hỏi cần review](../../specs/stripe-local/requirements.md). |

Kết thúc bằng `Ctrl+C` ở từng cửa sổ và đóng các terminal thử để kết thúc phiên chứa biến môi trường. Khi chia sẻ kết quả, bỏ khóa, cookie, nội dung `clientSecret` và ID phiên khỏi log hoặc ảnh.
