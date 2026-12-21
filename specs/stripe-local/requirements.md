# Kiểm thử Stripe Checkout trên máy phát triển

**Bản nháp để review** · Demo Store · React/Vite và Spring Boot · 15/12/2026

## Mục tiêu

Người phát triển có thể thực hiện một lần thanh toán bằng thẻ thử trong Stripe Sandbox, xác định bước bị lỗi và đối chiếu kết quả giữa Stripe với đơn hàng trong Store. Dùng tài khoản thử và cơ sở dữ liệu dev riêng. Các thao tác tạo đơn và xử lý thanh toán sẽ ghi dữ liệu vào DB này.

## Hiện trạng đã xác minh

Trong môi trường kiểm tra của nhánh `store-react`, Vite thiếu `VITE_STRIPE_PUBLISHABLE_KEY`. Khi có đủ hai tham số đơn hàng, component React hiển thị thông báo thiếu khóa và dừng trước bước tạo Checkout Session. Cấu hình Spring profile `dev` có giá trị mẫu cho hai biến Stripe. Cần xác nhận các biến thực tế trong tiến trình chạy API. [Hướng dẫn chạy và chẩn đoán](../../docs/runbooks/stripe-local.md)

## Tiêu chí nghiệm thu đề xuất

| Mã | Thao tác trên môi trường thử | Bằng chứng cần có |
| --- | --- | --- |
| AC1 | Đăng nhập, thêm sản phẩm và bấm Thanh toán ở giỏ | API tạo hoặc trả về đơn, URL checkout có cả `orderId` và `cartId`. |
| AC2 | Mở trang checkout từ bước trên | `create-session` trả 200, có trường `clientSecret`, form Stripe xuất hiện. Chỉ ghi nhận trường có mặt. |
| AC3 | So sánh trước khi trả tiền | Đơn vị tiền và tổng trên Stripe khớp với đơn Store theo quy tắc đã chốt cho thuế và vận chuyển. Nếu lệch, ghi số liệu và giữ tiêu chí này ở trạng thái chưa đạt. |
| AC4 | Thanh toán bằng thẻ thử thành công | Stripe CLI nhận `checkout.session.completed` của giao dịch thử và báo webhook local trả 200. Trình duyệt về `/orders`, API `verify` trả 200, đúng đơn xuất hiện trong danh sách đã thanh toán. |
| AC5 | Tải lại trang đơn vừa thanh toán | Danh sách có một bản ghi cho đơn đó. Ghi trạng thái giỏ nguồn sau khi cả webhook và verify hoàn tất, kiểm tra giỏ đang hoạt động của tài khoản thử. |

## Hai quyết định cần review trước khi sửa code

1. **Tiền tệ và tổng thu.** Đơn tạo với `VND`, trong khi UI và Stripe dùng `USD`. Truy vấn tính tổng đơn cộng cả thuế và phí vận chuyển. Phần tạo Checkout Session hiện chuyển các dòng sản phẩm. Cần chốt tiền tệ, đơn vị giá và các thành phần phải thu. [Tạo đơn](../../apps/api/src/main/java/com/quochuy/store/service/impl/OrderServiceImpl.java) · [Tính tổng](../../apps/api/src/main/resources/mapper/OrderMapper.xml) · [Tạo phiên Stripe](../../apps/api/src/main/java/com/quochuy/store/service/impl/PaymentServiceImpl.java)
2. **Kết quả cuối của giỏ nguồn.** Với đơn đã trả tiền, webhook gọi `clearCart` còn verify gọi `markCartCheckedOut` nếu luồng tương ứng chuyển được đơn từ `PENDING` sang `PAID`. Chốt trạng thái giỏ và quy tắc giữ dòng hàng khi hai luồng đến theo thứ tự khác nhau. Nguyên nhân của giỏ `LOCKED` từng được báo vẫn chưa xác minh. [Mapper giỏ](../../apps/api/src/main/resources/mapper/CartMapper.xml) · [Báo cáo trước](../../docs/known-issues.md)

## Kết quả hiện tại

Đã kiểm tra nạp biến Vite và render riêng hai nhánh thiếu tham số, thiếu khóa. AC1–AC5 còn chờ chạy với Stripe Sandbox và DB dev. Khi review, ghi cho từng AC phiên bản code, kết quả thực tế, bước đầu tiên bị lỗi và phần cần sửa. Biên bản chỉ cần mã HTTP, trạng thái và số tiền thử đã bỏ thông tin nhận dạng.
