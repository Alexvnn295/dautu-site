# Kiếm tiền và ranh giới pháp lý

> Tài liệu này tóm tắt kết quả tra cứu ngày 10/12/2026 để định hướng dự án. Đây không phải tư vấn pháp lý hay thuế.
> Trước khi nhận khoản tiền đầu tiên từ website, hãy nhờ luật sư và kế toán xác nhận lại theo văn bản hiện hành.

## 1. Bốn ranh giới không được vượt

### 1.1. Không khuyến nghị mua, bán, nắm giữ chứng khoán
- Luật Chứng khoán 2019, khoản 32 Điều 4: tư vấn đầu tư chứng khoán là việc cung cấp cho khách hàng kết quả phân tích, báo cáo phân tích và đưa ra khuyến nghị liên quan đến việc mua, bán, nắm giữ chứng khoán. Đây là nghiệp vụ kinh doanh chứng khoán, cần giấy phép của Ủy ban Chứng khoán Nhà nước.
- Tiền lệ: tháng 4/2026, UBCKNN phạt CTCP Đầu tư ITP 225 triệu đồng và cấm chào bán, giao dịch chứng khoán 2 năm vì đăng trên website các báo cáo phân tích mã cổ phiếu kèm khuyến nghị mua, bán, nắm giữ khi chưa có giấy phép (căn cứ xử phạt: điểm a khoản 5 Điều 24 Nghị định 156/2020/NĐ-CP; Điều 306 Nghị định 155/2020/NĐ-CP).

| Được làm trên website công khai | Không làm |
|---|---|
| Số liệu quá khứ, bảng lọc, thứ hạng phần trăm theo tiêu chí mô tả | “Nên mua”, “điểm mua”, “giá mục tiêu”, “tín hiệu” cho một mã cụ thể |
| Công cụ tính với tham số do người dùng tự nhập | Danh mục mẫu “nên theo”, sao chép lệnh |
| Kiến thức, phương pháp, giải thích khái niệm | Phòng Zalo/Telegram “phím hàng”, khoá học kèm khuyến nghị |
| So sánh kênh, so sánh quỹ bằng số liệu | Hứa hẹn mức sinh lời |

Nhận định cá nhân về từng mã chỉ nằm trong kho riêng tư `dautu-analysis`, dùng cho chính mình, không phát hành.
Bộ lọc `src/dautu/compliance.py` chặn các cụm từ trên ở mọi tệp của bản dựng; có 40 kiểm thử cho bộ lọc.

### 1.2. Dữ liệu thuộc về nguồn
Các điểm cuối đang dùng là công khai nhưng không phải API có cam kết; điều khoản của từng nguồn có thể hạn chế phân phối lại. Website chỉ hiển thị số liệu cuối ngày và phép tính dẫn xuất, ghi rõ nguồn, có đường liên hệ để chủ dữ liệu yêu cầu điều chỉnh.
**Trước khi thu tiền ở quy mô đáng kể: chuyển sang nguồn có hợp đồng** (SSI FastConnect Data, DNSE LightSpeed, FiinGroup, Vietstock…).
Thư viện `vnstock` không được dùng làm lõi: giấy phép riêng của nó chỉ cho mục đích cá nhân, nghiên cứu, phi thương mại; dùng thương mại cần tác giả cho phép.

### 1.3. Dữ liệu cá nhân của người xem
Hiện website không thu thập gì (không tài khoản, không biểu mẫu, không cookie theo dõi). Khi thêm bản tin email, tài khoản hay công cụ có cookie, cần tuân thủ Luật Bảo vệ dữ liệu cá nhân (Luật 91/2025/QH15, hiệu lực 01/01/2026): thông báo mục đích, xin đồng ý rõ ràng, cho rút lại. Cấu hình `monetization.analytics` chỉ nhận công cụ không cookie; đặt `cookieless: false` thì bản dựng dừng.

### 1.4. Không tổng hợp tin tức
Website cá nhân không cần giấy phép, nhưng trang tổng hợp tin tức từ báo chí thuộc diện “trang thông tin điện tử tổng hợp” phải xin phép (Nghị định 147/2024/NĐ-CP). Dự án không chép hay tổng hợp tin; bài kiến thức đều tự viết.

## 2. Lộ trình theo bốn hướng đã chọn

| Giai đoạn | Việc chính | Điều kiện để bước sang | Kiếm tiền từ đâu |
|---|---|---|---|
| **1. Dùng cho chính mình** (tháng 0–2) | Chạy dữ liệu thật hằng ngày; ghi danh mục và nhật ký quyết định ở kho riêng; soát số liệu với nguồn chính thức | 30 ngày chạy liên tục không lỗi số liệu | Quyết định đầu tư có căn cứ hơn, bớt phí và thuế do mua bán thừa |
| **2. Website công khai + nội dung** (tháng 1–6) | Tên miền riêng; 12 → 40 bài kiến thức; mỗi bài một clip ngắn cho kênh, clip dẫn về công cụ trên web | 3.000 lượt xem tự nhiên/tháng, 3 bài vào trang đầu kết quả tìm kiếm | Chưa thu tiền; xây lượng người xem và uy tín |
| **3. Liên kết giới thiệu, tài trợ** (tháng 6–12) | Bật `monetization.affiliates` cho đối tác có chương trình chính thức (mở tài khoản chứng khoán, nền tảng quỹ); mỗi liên kết có nhãn | Đã chuyển nơi lưu trữ khỏi GitHub Pages; kế toán xác nhận cách kê khai | Hoa hồng giới thiệu; tài trợ bài kiến thức có ghi rõ |
| **4. Gói trả phí** (sau 12 tháng) | Tính năng công cụ: cảnh báo theo điều kiện người dùng tự đặt, xuất dữ liệu, đồng bộ danh mục, bộ lọc lưu sẵn | Dữ liệu có hợp đồng; đăng ký kinh doanh; chính sách dữ liệu cá nhân; cổng thanh toán | Thuê bao công cụ và dữ liệu. **Không bán khuyến nghị.** |

### Chỉ số theo dõi (chỉ áp dụng cho website và kênh)
- Lượt xem tự nhiên theo trang; tỷ lệ bấm từ kết quả tìm kiếm; thời gian ở lại trang công cụ.
- Tỷ lệ clip → web (đặt tham số nguồn trên liên kết ở mô tả clip).
- Số lượt dùng từng công cụ (khi đã bật đo lường không cookie).
- Giai đoạn 3: thu nhập trên 1.000 lượt xem, theo từng vị trí liên kết.

### Thử nghiệm A/B nên làm sớm
1. Tiêu đề trang chủ: câu hỏi “100 triệu… thành bao nhiêu?” so với tiêu đề mô tả chức năng.
2. Bài kiến thức có hay không có khối “Thử trên số liệu” ở đầu bài.
3. Clip dẫn về công cụ so với clip dẫn về bài viết.

## 3. Danh sách soát trước khi bật từng thứ

**Đo lượt xem** — chọn công cụ không cookie; điền `script_src`; kiểm tra trang Quyền riêng tư đã tự đổi câu chữ; chạy lại kiểm thử.

**Liên kết giới thiệu** — đối tác có chương trình giới thiệu chính thức và cho phép cá nhân tham gia; đọc điều khoản về cách ghi nhãn; điền `monetization.affiliates`; kiểm tra trang Miễn trừ đã nêu tên đối tác; không đặt liên kết trong bảng số liệu; không viết lời khuyên chọn đối tác.

**Quảng cáo** — cần hộp đồng ý cookie (chưa có trong mã); cân nhắc ảnh hưởng tốc độ tải và độ tin cậy trước khi làm.

**Thu tiền trực tiếp** — nguồn dữ liệu có hợp đồng; hình thức kinh doanh và thuế đã được kế toán xác nhận (thu nhập từ quảng cáo, tiếp thị liên kết là thu nhập kinh doanh của cá nhân; ngưỡng doanh thu chịu thuế và cách khấu trừ tại nguồn đã thay đổi trong năm 2026); điều khoản sử dụng; chính sách hoàn tiền; quy trình xử lý dữ liệu cá nhân.

## 4. Thuế của chính nhà đầu tư (hiển thị trên website)
Bảng ở `config/reference.yaml` theo Luật Thuế thu nhập cá nhân số 109/2025/QH15, hiệu lực 01/7/2026: chuyển nhượng chứng khoán 0,1% trên giá chuyển nhượng từng lần; chứng chỉ quỹ mở nắm giữ từ 2 năm kể từ ngày mua được miễn; lợi tức quỹ chia được giảm 50% số thuế; lãi tiền gửi tại tổ chức tín dụng được miễn; tài sản số và vàng miếng 0,1% (với vàng miếng, Chính phủ quy định ngưỡng và thời điểm áp dụng). Mỗi dòng trên website ghi căn cứ; cần soát lại khi có văn bản mới.
