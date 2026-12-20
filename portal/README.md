# phantichtaichinh.com

Trang chủ của tên miền, chạy trên Cloudflare Workers (chỉ tài nguyên tĩnh, gói miễn phí).

| Địa chỉ | Nội dung | Kho mã |
|---|---|---|
| phantichtaichinh.com, www | Trang này | `dautu-site`, thư mục `portal/` |
| dautu.phantichtaichinh.com | Đầu tư | `dautu-site`, thư mục gốc |
| bongda.phantichtaichinh.com | Bóng đá (đang chuẩn bị) | — |
| vietlott.phantichtaichinh.com | Vietlott (đang chuẩn bị) | — |

Thêm một chuyên mục mới: tạo Worker riêng với `routes: [{ "pattern": "<ten>.phantichtaichinh.com", "custom_domain": true }]`,
rồi đổi thẻ tương ứng trong `public/index.html` từ "Đang chuẩn bị" thành liên kết.

Triển khai: Cloudflare > Workers & Pages > Create > Import a repository > chọn kho `dautu-site`, mục Root directory đặt `portal`. Không cần lệnh dựng;
lệnh triển khai `npx wrangler deploy`. Cloudflare tự tạo DNS và chứng chỉ cho các tên miền trong `routes`.
