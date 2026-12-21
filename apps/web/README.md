# Store React

Ứng dụng bán nội thất dùng React 18, React Router, TanStack Query và Vite. Giao diện tiếng Việt, dùng ảnh từ module Store gốc và lấy dữ liệu từ Spring Boot trong `apps/api`. Xem [quy ước frontend](AGENTS.md).

## Chạy trên Windows

Cần Node.js theo [package.json](package.json). Khởi động PostgreSQL, Redis, RabbitMQ và Spring Boot theo [README gốc](../../README.md#local-development). Dùng tài khoản thử trong DB dev. Tài khoản có `ROLE_ADMIN` mở được khu vực quản trị.

Mở cửa sổ PowerShell khác tại gốc `demo_store` và chạy các lệnh sau.

```powershell
Set-Location .\apps\web
npm.cmd ci
npm.cmd run dev
```

Mở [http://localhost:3000](http://localhost:3000). Cổng 3000 khớp mặc định của Spring Boot cho URL frontend và callback sản phẩm. Proxy mặc định gọi `http://127.0.0.1:8080`. Để dùng backend hoặc cổng khác, sao chép `.env.example` thành `.env` và đặt `STORE_BACKEND_URL` hoặc `STORE_PORT`.

Nếu đổi cổng React, cập nhật `FRONTEND_URL`, `NEXT_REVALIDATE_PRODUCTS_URL` ở tiến trình Spring và redirect URI Google tương ứng.

Các lệnh kiểm tra từ `apps/web`.

```powershell
npm.cmd run check
npm.cmd run build
npm.cmd run preview
```

`preview` dùng cùng cổng và proxy với `dev`. Dừng tiến trình `dev` trước khi chạy `preview`. Khi triển khai `dist/` qua máy chủ khác, phục vụ các đường dẫn trang bằng fallback `index.html` và cấu hình proxy cùng origin cho API, OAuth và WebSocket. Các endpoint hỗ trợ đăng xuất, tải ảnh và callback sản phẩm nằm trong `server/store-middleware.ts`. [Vite preview.proxy](https://vite.dev/config/preview-options#preview-proxy)

## Kiểm kê Next.js và API Spring Boot

Các đường dẫn trong cột API dưới đây tương đối với `/api/backend`, trừ OAuth, WebSocket và các endpoint ghi rõ tiền tố khác.

| Nhóm | Trang và tính năng đã chuyển | API |
| --- | --- | --- |
| Phiên đăng nhập | `/login`, đăng nhập mật khẩu và Google, phục hồi phiên, đăng xuất, bảo vệ trang và phân quyền admin | `POST /auth/login`, `GET /auth/me`, `GET /auth/refresh`, `/oauth2/authorization/google`, `/login/oauth2/code/google`, `POST /api/store/logout` |
| Cửa hàng | `/`, `/about`, `/products`, `/products/:id`. Carousel, sản phẩm nổi bật, tìm kiếm, lưới/danh sách, chi tiết, điểm đánh giá và chia sẻ | `/product/featuredProducts`, `/product/fetchAllProducts`, `/products/search?search=…`, `/product/{id}`, `/review/fetchProductRating/{id}` |
| Giỏ hàng | `/cart`, huy hiệu số lượng, thêm/cập nhật/xóa, tổng tiền và tạo đơn | `GET /cart/count`, `GET /cart/details`, `POST /cart/add`, `POST /cart/update-item-cart`, `DELETE /cart/remove/{cartItemId}`, `POST /order/create` với `Idempotency-Key` |
| Yêu thích và đánh giá | `/favorites`, `/reviews`, xem/viết đánh giá ở trang chi tiết và thao tác xóa ở trang cá nhân | `GET /product/fetchProductUserFavorites`, `GET /favorites/check/{productId}`, `POST /favorites`, `DELETE /favorites/{id}`, `GET /review/fetchProductReviews/{id}`, `GET /review/review-does-not-exist/{id}`, `POST /review/createReview`, `GET /review/fetchProductReviewsByUser/`, `DELETE /review/deleteReviewByUser/{id}` |
| Thanh toán | `/checkout` với Stripe Embedded Checkout, `/orders` và xác minh sau khi Stripe chuyển hướng | `POST /payment/create-session`, `GET /payment/verify?sessionId=…`, `GET /orders/is-paid` |
| Quản trị | `/admin/sales`, `/admin/products`, `/admin/products/create`, `/admin/products/:id/edit`, `/admin/users`, `/admin/ai/rag` | `/admin/orders`, `/product/fetchAdminProducts`, `/product/fetchAdminProductDetails/{id}`, `/product/createProduct`, `/product/updateProduct/{id}`, `/product/deleteProduct/{id}`, `/admin/users`, `/admin/users/create`, `PUT /admin/users/{id}`, `POST /admin/rag/documents/import` |
| Chat và thông báo | `/chat`, tìm người dùng, hội thoại trực tiếp, hỗ trợ/AI, tải lịch sử, trạng thái đã xem, thông báo và đánh dấu đã đọc | `/user/chatable`, `/conversations`, `/conversations/direct`, `/conversations/admin/me`, `/conversations/ai/me`, `/conversations/{id}/messages`, `/messages`, `/conversations/{id}/seen`, `/notifications`, `/notifications/unread-count`, `/notifications/{id}/read`, `/notifications/read-all`, `/notifications/mark-read-by-conversation`, SockJS/STOMP qua `/ws` |

### Routing, fetch và cookie

- Next App Router dùng route groups, trang động, layout và middleware. Bản React dùng `BrowserRouter`, layout lồng nhau và kiểm tra phiên qua `/auth/me`. `next/link` và `next/image` được thay bằng liên kết React Router và ảnh HTML. [React Router](https://reactrouter.com/start/declarative/routing)
- Next fetch dữ liệu trong server components, Server Actions và route handlers, đọc cookie qua `next/headers`, dùng cache tags và hydrate một số query. React truy vấn từ trình duyệt và làm mới dữ liệu liên quan sau khi ghi qua TanStack Query.
- Proxy Next chuyển tiếp `Cookie` và `Set-Cookie`, nhưng có wrapper dùng `POST` để refresh. Vite proxy `/api/backend` và `/ws` cùng origin. Browser gửi `credentials: 'include'` và nhận ba cookie `HttpOnly` từ Spring. Khi gặp `401`, React gọi đúng `GET /auth/refresh`, đồng bộ các request đổi phiên và thử lại một lần. Proxy bỏ riêng `accessToken` khi gửi login hoặc refresh để cookie hết hạn không chặn Spring trước khi request vào controller. [Vite server.proxy](https://vite.dev/config/server-options#server-proxy)
- Spring gọi `POST /api/revalidate/products` đồng bộ khi tạo, sửa hoặc xóa sản phẩm. React xác nhận callback bằng HTTP 204. Sau thao tác quản trị, React làm mới các query sản phẩm và danh sách yêu thích đang hiển thị.
- Luồng tạo sản phẩm có thể dùng URL ảnh. Để tải tệp lên bucket Supabase như bản gốc, đặt `STORE_SUPABASE_URL`, `STORE_SUPABASE_KEY` và `STORE_SUPABASE_BUCKET` trên máy chủ React. Endpoint upload xác minh quyền admin qua Spring. Bản ghi sản phẩm được tạo qua Spring Boot.

## Các điểm phụ thuộc backend và dịch vụ

- **Đánh giá cá nhân.** Lần kiểm thử trước ghi nhận lỗi khi liệt kê và xóa đánh giá. [ReviewMapper.xml](../api/src/main/resources/mapper/ReviewMapper.xml) hiện sắp xếp theo `r.created_at DESC`. Khi kiểm tra lại, thử riêng thao tác xóa vì [ReviewMapper.java](../api/src/main/java/com/quochuy/store/mapper/ReviewMapper.java) vẫn nhận `reviewId` dạng `String`, còn model dùng UUID.
- **Sửa thông tin sản phẩm.** Lần kiểm thử trước ghi nhận HTTP 500 ở `POST /product/updateProduct/{id}`. MyBatis nhận một tham số `productId` và đối tượng `product`, còn SQL tham chiếu trực tiếp `name`, `price` và các trường cùng cấp. Kiểm tra binding trong `ProductMapper.xml` khi tái hiện.
- **Đổi ảnh sản phẩm đã tạo.** Controller dùng `GET /product/updateProductImage/{id}` với request body. Fetch của trình duyệt không gửi body với GET. Mapper còn ghi `image_url` trong khi API đọc/tạo sản phẩm dùng `image`. Trang sửa hiển thị ảnh hiện tại. Thay ảnh cần endpoint ghi phù hợp và thống nhất cột đọc/ghi.
- **Google, Stripe, Supabase và AI.** Google cần redirect URI được đăng ký cho origin React. Stripe cần khóa công khai `VITE_STRIPE_PUBLISHABLE_KEY`, chìa khóa backend tương ứng và `FRONTEND_URL` đúng cho đường dẫn trả về. Tải ảnh và AI/RAG cần cấu hình dịch vụ theo môi trường đang dùng.

## Kiểm thử

Bản build gồm kiểm tra TypeScript và build Vite. Danh sách sau ghi nhận lần kiểm thử trước trong Chrome với `npm run preview`, JAR Spring Boot và PostgreSQL thử riêng. Với nhánh hiện tại, kiểm tra lại tính năng đã sửa và đối chiếu [các vấn đề đã biết](../../docs/known-issues.md), đặc biệt ca giỏ có cả ACTIVE và LOCKED.

- Đăng nhập mật khẩu, ba cookie, refresh khi access cookie hết hiệu lực và đăng xuất.
- Danh mục, tìm kiếm, thêm 2 sản phẩm rồi cập nhật lên 4. Số lượng, huy hiệu và tổng tiền khớp sau khi tải lại.
- Xóa khỏi giỏ, tạo đơn, mở trang thanh toán, mở danh sách đơn, thêm/xóa yêu thích và gửi/xem đánh giá sản phẩm.
- Tạo/xóa sản phẩm bằng URL ảnh và xem/tạo/sửa người dùng trong trang quản trị.
- Chat trực tiếp giữa hai phiên, STOMP, thông báo mở đúng hội thoại, trạng thái đã xem, mở widget hỗ trợ và tạo hội thoại AI.

Đã kiểm tra redirect Google bước đầu. Đăng nhập Google hoàn chỉnh, giao dịch Stripe, tải tệp lên Supabase, câu trả lời của AI và import RAG cần môi trường tích hợp tương ứng.
