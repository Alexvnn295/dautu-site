# Kiểm thử

Lượt chạy đầy đủ gần nhất: 11/12/2026, Python 3.13.18, pandas 3.0.5, Node 22, Chrome không giao diện.
**371 kiểm thử, tất cả đạt** (276 không cần trình duyệt + 95 trên trình duyệt thật), cảnh báo của thư viện được coi là lỗi (`-W error`).

## 1. Các tầng kiểm thử

| Tầng | Tệp | Số ca | Chứng minh điều gì |
|---|---|---:|---|
| Hàm phân tích | `tests/test_core.py` | 31 | Lợi nhuận, CAGR, biến động, sụt giảm, Sharpe, beta, RSI, XIRR, mua định kỳ khớp ví dụ tính tay và ví dụ đã công bố (XIRR của Microsoft Excel, RSI của Wilder) |
| Bảng chỉ số | `tests/test_tables.py` | 20 | Thứ hạng phần trăm, chỉ số bình quân nhóm quỹ, bảng quỹ/cổ phiếu, gói so sánh kênh; năm chưa trọn, kỳ đo đúng độ dài |
| Bộ đọc nguồn | `tests/test_sources.py` | 79 | Mỗi nguồn: đọc đúng, chuẩn hoá đơn vị và múi giờ, chịu được phản hồi rỗng hoặc sai cấu trúc; dòng cả năm và dòng theo quý của Vietcap; giá điều chỉnh và phân trang của VNDirect FInfo; ngày theo múi giờ sàn của Yahoo |
| Phân ngành | `tests/test_industries.py` | 4 | Bảng 24 nhóm hợp lệ; phủ đủ mẫu danh mục thật; thứ tự gán ngoại lệ theo mã → ICB cấp 4 → ICB cấp 3 → tên ngành của nguồn |
| HTTP | `tests/test_http.py` | 18 | Thử lại, giãn cách (kể cả giãn cách và thời gian chờ riêng cho máy chủ chậm), ngắt mạch theo máy chủ, ngân sách thời gian, nhật ký |
| Pipeline | `tests/test_pipeline.py` | 22 | Thu thập với **mạng giả** theo đúng định dạng từng nguồn → phân tích → gói JSON; mất toàn bộ nguồn; dự phòng hai tầng khi nguồn chính và nguồn dự phòng thứ nhất cùng hỏng; dừng sớm và có ghi chú khi nguồn trả phản hồi rỗng; cộng dồn giá vàng |
| Kiểm tra dữ liệu | `tests/test_validate.py` | 20 | Phát hiện chuỗi ngắn, ngày sai thứ tự, giá âm, vượt biên độ theo sàn, dữ liệu cũ; kiểm tra cấu trúc gói JSON |
| Tuân thủ | `tests/test_compliance.py` | 40 | 19 cách diễn đạt mang tính khuyến nghị bị chặn; 13 câu trung tính hoặc phủ định được phép; quét chữ hiển thị của HTML; bản dựng và mã nguồn sạch |
| Dựng website | `tests/test_sitegen.py` | 28 | Tệp đầu ra, liên kết nội bộ, JSON hợp lệ, không nạp tài nguyên từ máy chủ ngoài, sơ đồ trang, cấu hình kiếm tiền/đo lường an toàn, chống chèn mã qua cấu hình; bản một trang cho Artifact không mang tệp bên thứ ba |
| Dòng lệnh | `tests/test_cli.py` | 6 | Mã thoát; không đủ dữ liệu thì không xuất bản; soát bản dựng bị sửa |
| Thăm dò | `tests/test_probe.py` | 4 | Công cụ thăm dò chạy không mạng và với mạng giả |
| JavaScript ↔ Python | `tests/test_finance_js.py`, `tests/js/*.test.js` | 4 (+21 ca Node) | Cùng phép tính, hai ngôn ngữ ra cùng kết quả (25 bộ dòng tiền XIRR, 7 kịch bản mua định kỳ…); quy tắc chọn màu chữ đạt tương phản AA trên toàn bộ không gian màu |
| Giao diện | `tests/e2e/test_ui.py` | 95 | Xem mục 2 |

## 2. Kiểm thử giao diện (trình duyệt thật)

Bản dựng dữ liệu mẫu được phục vụ qua HTTP cục bộ và mở bằng Chromium. **Mọi lỗi console, lỗi script, yêu cầu mạng hỏng đều làm kiểm thử thất bại.**

- **15 màn hình × 2 kích thước** (1280px và 390px): hiện đúng tiêu đề, đúng mục điều hướng, không tràn ngang, không lọt chữ `undefined`/`NaN`/`null`.
- **Con số trên màn hình khớp gói JSON do Python tính**: trang chủ (kể cả khi đổi năm, đổi số tiền, trừ lạm phát), bảng kênh, bảng quỹ, bảng cổ phiếu, trang chi tiết, công cụ mua định kỳ (đối chiếu với `core.dca`).
- **Thao tác**: lọc, tìm, sắp xếp (ô trống luôn xuống cuối), so sánh tối đa 4 quỹ và màu không đổi khi bỏ bớt quỹ, bốn công cụ tính, sổ danh mục (tự điền giá, lưu, tải lại trang, sao lưu, xoá hai bước, khôi phục).
- **Sự cố**: tệp dữ liệu trả lỗi 503 → hiện thông báo và nút tải lại, bấm lại là xem được; thiếu thư viện biểu đồ → vẫn xem được bảng số liệu; bộ nhớ trình duyệt bị chặn hoặc chứa dữ liệu hỏng → trang Danh mục vẫn chạy; tắt JavaScript → vẫn đọc được bài kiến thức.
- **An toàn**: tên quỹ, tên mã, ghi chú chứa thẻ HTML/script chỉ hiện dưới dạng chữ trên mọi màn hình và trong tooltip biểu đồ; không yêu cầu nào đi ra ngoài website.
- **Trợ năng**: axe-core 4.10 với bộ quy tắc WCAG 2.1 A/AA + best-practice trên 12 màn hình × 2 giao diện (sáng, tối), **0 vi phạm**; tương phản chữ ≥ 4,5:1; liên kết bỏ qua điều hướng; mọi ô nhập có nhãn; mọi biểu đồ có mô tả và bảng số liệu đi kèm.
- Ảnh chụp các màn hình chính (máy tính, điện thoại, giao diện tối) lưu ở `e2e/shots/` để người duyệt xem lại.

## 3. Lỗi thật đã bắt được trong quá trình kiểm thử

| # | Lỗi | Bắt bằng | Hậu quả nếu lọt |
|---|---|---|---|
| 1 | Chỉ số bình quân nhóm quỹ bị xáo thứ tự tháng khi các quỹ ra đời ở thời điểm khác nhau | Soát ảnh chụp trang chủ, rồi viết kiểm thử hồi quy | Nhóm quỹ cổ phiếu hiện −35% trong một năm thị trường tăng |
| 2 | Bộ đọc danh mục mã bỏ sót toàn bộ 403 mã sàn HOSE (dữ liệu thật ghi sàn là `HSX`) | Chạy bộ đọc trên tệp thật tải từ GitHub | Rổ dự phòng VN30 rỗng, bảng cổ phiếu thiếu ngành |
| 3 | Kỳ “1 năm”, “5 năm” của kênh tính theo tháng dài hơn thực tế tới gần một tháng | Kiểm thử tính tay | Lợi nhuận kênh tiền gửi, nhóm quỹ bị thổi lên |
| 4 | Bản lưu danh mục hỏng trong trình duyệt làm trắng trang Danh mục | Kiểm thử giao diện | Người dùng mất quyền truy cập sổ của mình |
| 5 | Chữ trắng trên ô màu trung tính không đủ tương phản; trạng thái sắp xếp đặt sai phần tử; vùng cuộn không dùng được bằng bàn phím; nội dung nằm ngoài vùng có tên | axe-core | Người dùng trình đọc màn hình và người thị lực yếu khó dùng |
| 6 | Thư viện biểu đồ bản 5.6.0 có cảnh báo bảo mật (CVE-2026-45249) | `npm audit` | Không khai thác được ở website này (không dùng loại biểu đồ bị ảnh hưởng), nhưng đã nâng lên 6.1.0 |
| 7 | Tên quỹ dài che nhau trên biểu đồ điểm ở màn hình hẹp | Soát ảnh chụp | Không biết điểm nào là kênh nào |
| 8 | Bảng năm trong biểu đồ ghi “2026” cho năm chưa trọn; nhãn “−0%” | Kiểm thử giao diện, soát ảnh | Gây hiểu nhầm |
| 9 | Bộ đọc chỉ số cơ bản Vietcap: dòng cả năm (`quarter` = 5) bị ghi nhãn “Q5” và lấn dòng quý cùng năm; không nhận trường biên lợi nhuận `afterTaxProfitMargin`; phản hồi rỗng `{}` kèm mã 200 bị bỏ qua không ghi chú | Đối chiếu với mã ETL của dự án dlck-vn (đang chạy thật với cùng điểm cuối), 11/12/2026 | Nhãn kỳ sai; P/E, P/B mất lặng lẽ mà không có ghi chú |
| 10 | Chuỗi tỷ giá USD/VND từ Yahoo bị lùi một ngày vào mùa hè (nến ngày mở lúc 0 giờ London = 23:00 UTC hôm trước) | Đối chiếu với dlck-vn | Lệch ngày giữa tỷ giá và các kênh quy đổi (vàng, Bitcoin) |
| 11 | Gọi Vietcap IQ cách nhau 0,4 giây, dày hơn nhiều so với giãn cách bắt buộc 3 giây mà dlck-vn đặt cho cùng điểm cuối | Đối chiếu với dlck-vn | Nguy cơ bị nguồn từ chối ngay lượt chạy thật đầu tiên |

## 4. Những gì CHƯA được kiểm chứng

| Hạng mục | Vì sao chưa | Cách kiểm chứng |
|---|---|---|
| Các điểm cuối dữ liệu thật (Vietcap, Fmarket, Entrade, VNDirect, Vietcombank, BTMC, GiaVang, Yahoo, World Bank, Binance) | Môi trường xây dựng không được phép gọi các máy chủ này | Chạy workflow “Thăm dò nguồn dữ liệu” (24 phép thử); báo cáo nêu từng nguồn đạt hay lỗi và cấu trúc phản hồi |
| Tên trường của Vietcap IQ, VNDirect FInfo, Yahoo, Binance | **Đã đối chiếu** với mã ETL của dlck-vn ngày 11/12/2026 (mã đang chạy thật, không kèm mẫu phản hồi); vẫn chưa gọi thật | Như trên |
| Hai tệp dữ liệu công khai trên GitHub (`symbols.json`, `ratios.json`) | **Đã kiểm chứng** với tệp thật tải ngày 10/12/2026 | — |
| Ba workflow GitHub Actions | Chưa có kho để chạy | Chạy lần đầu theo `docs/VAN-HANH.md`; cú pháp YAML và tên tham số của các action bản v7 đã đối chiếu |
| Quy mô dữ liệu thật (~100 mã, ~60 quỹ, lịch sử từ 2000) | Mới chạy trên bộ mẫu 40 mã, 24 quỹ | Xem dung lượng và thời gian ở lượt chạy thật đầu tiên |
| Trình duyệt ngoài Chromium (Safari, Firefox) | Môi trường chỉ có Chrome | Mở thử trên điện thoại và máy tính thật |

Các bộ đọc của những nguồn chưa gọi được hiện được kiểm thử trên phản hồi dựng theo đúng cấu trúc mà bốn dự án mã nguồn mở tham khảo đang đọc. Nếu một nguồn trả cấu trúc khác, lượt chạy thật sẽ ghi “gọi được nhưng bộ đọc không ra dữ liệu” ở báo cáo thăm dò, website giữ bản cũ, và việc sửa chỉ nằm trong một hàm `parse_*`.

## 5. Chạy lại

```bash
python -m pytest -q -W error --ignore=tests/e2e     # ~25 giây
python -m pytest -q tests/e2e                        # ~5 phút
node --test tests/js/finance.test.js tests/js/contrast.test.js
```
