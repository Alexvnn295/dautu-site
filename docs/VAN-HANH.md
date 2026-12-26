# Vận hành

## 1. Lần đầu đưa lên GitHub

| Bước | Làm ở đâu | Ghi chú |
|---|---|---|
| 1. Tạo kho `dautu-site` (**public**) | github.com/new | GitHub Pages miễn phí cần kho public |
| 2. Đẩy mã lên nhánh `main` | máy cá nhân hoặc Claude | workflow “Kiểm thử” tự chạy |
| 3. Chạy tay “Thăm dò nguồn dữ liệu” | tab Actions | xem nguồn nào gọi được từ máy GitHub (kết quả ở phần Summary và nhánh `probe-results`) |
| 4. Chạy tay “Cập nhật dữ liệu và xuất bản” | tab Actions | tạo nhánh `gh-pages` |
| 5. Bật Pages | Settings → Pages → Deploy from a branch → `gh-pages` / root | chỉ làm một lần |
| 6. Điền `contact`, `channel_url`, tên thương hiệu | `config/site.yaml` | trước khi quảng bá |

Nếu ở bước 4 các nguồn dữ liệu đều lỗi, workflow xuất bản **bản mẫu có dán nhãn** để website không trống, và báo cảnh báo. Khi nguồn chạy lại, lượt sau tự thay bằng dữ liệu thật.

## 2. Lịch chạy tự động

| Workflow | Khi nào | Làm gì |
|---|---|---|
| Kiểm thử (`ci.yml`) | mỗi lần đẩy mã, mỗi pull request | 276 kiểm thử không mạng + bản dựng mẫu + 95 kiểm thử giao diện |
| Cập nhật dữ liệu (`daily.yml`) | 18:40 thứ 2–6 và 09:10 thứ 3–7 (giờ VN) | lấy dữ liệu → kiểm tra → dựng → xuất bản |
| Thăm dò (`probe.yml`) | 10:20 thứ Hai, hoặc chạy tay | báo cáo tình trạng từng nguồn |

Một lượt cập nhật dữ liệu thật mất khoảng 10–20 phút. Phần lâu nhất là chỉ số cơ bản của Vietcap: gọi từng mã, cách nhau 3 giây (nhịp mà dự án dlck-vn đang dùng với cùng điểm cuối). Thời gian thu thập tối đa là 25 phút (`--budget 1500`); hết thời gian thì các mã còn lại để trống P/E, P/B trong ngày đó, website vẫn xuất bản.

GitHub tự tắt lịch chạy của kho không có hoạt động trong 60 ngày. Nếu thấy lịch dừng, vào tab Actions bấm **Enable workflow**.

## 3. Đọc kết quả một lượt chạy

Phần **Summary** của lượt chạy in 45 dòng cuối của nhật ký. Dòng đầu có dạng:

```
[dautu] chế độ=real ngày=2026-12-10 số liệu={'indices': 4, 'stocks': 98, 'funds': 57, 'channels': 7} lỗi=0 cảnh báo=3
```

| Mã thoát | Nghĩa | Website |
|---|---|---|
| 0 | Dựng xong, đã qua bộ lọc tuân thủ và soát liên kết | được cập nhật |
| 2 | Không lấy được bộ dữ liệu cốt lõi nào (chỉ số, cổ phiếu, quỹ) | **giữ nguyên bản cũ** |
| 3 | Có cụm từ bị bộ lọc tuân thủ chặn, hoặc liên kết nội bộ hỏng | giữ nguyên bản cũ, workflow báo đỏ |

Trang **Trạng thái dữ liệu** trên website (`#du-lieu`) cho biết mỗi bộ số liệu mới đến ngày nào, lấy từ nguồn nào, các cảnh báo chất lượng và ghi chú của lượt chạy.

## 4. Sự cố thường gặp

| Hiện tượng | Nguyên nhân hay gặp | Cách xử lý |
|---|---|---|
| Ghi chú “Máy chủ … lỗi liên tiếp nên bị bỏ qua” | Nguồn chặn IP nước ngoài hoặc đang bảo trì | Chạy “Thăm dò”. Nếu nguồn chính lỗi lâu dài: xem mục 5 |
| Bảng cổ phiếu thiếu P/E, P/B | Điểm cuối chỉ số cơ bản của Vietcap không trả, hoặc ghi chú “phản hồi rỗng” (máy chủ trả thân rỗng kèm mã 200) | Trang vẫn chạy với ROE, ROA từ bộ dữ liệu GitHub; cột P/E để trống. Lặp lại nhiều ngày liền: chạy “Thăm dò”, thử tăng `HOST_INTERVAL` trong `src/dautu/http.py` |
| Cảnh báo “… phiên biến động quá biên độ” | Giá chưa điều chỉnh sau chia tách, cổ tức | Bình thường nếu ít; nhiều thì đối chiếu nguồn |
| Cảnh báo “chỉ lấy được NAV của x/y quỹ” | Fmarket giới hạn tần suất | Lượt 09:10 sáng hôm sau thường bù đủ |
| Nhật ký dựng ghi “quỹ mở KHÔNG ĐẠT” | Fmarket chặn, chậm hoặc trả thiếu quỹ | Website tự dùng gói quỹ của bản đang chạy (NAV không quá 12 ngày); quá hạn thì mục Quỹ mở tự ẩn |
| Kênh vàng ghi “giá thế giới quy đổi” | Chưa tích luỹ đủ 3 năm giá SJC | Đúng thiết kế. Pipeline tự cộng dồn giá SJC mỗi ngày vào `data/store/gold_sjc.csv` |
| Workflow báo đỏ với `[tuân thủ]` | Nội dung mới có cụm mang tính khuyến nghị | Sửa câu chữ trong `site/content/*.yaml`; không tắt bộ lọc |
| Website 404 sau khi đổi tên kho | `site.url` chưa đổi | Sửa `config/site.yaml`, chạy lại workflow xuất bản |

## 5. Khi một nguồn dữ liệu đổi cấu trúc hoặc ngừng

1. Chạy “Thăm dò nguồn dữ liệu”. Thư mục `raw/` của báo cáo có cấu trúc và 3.000 ký tự đầu của từng phản hồi.
2. Sửa hàm `parse_*` tương ứng trong `src/dautu/sources/`. Thêm một kiểm thử dùng đúng đoạn phản hồi mới làm fixture.
3. Nếu nguồn ngừng hẳn: thêm adapter mới theo cùng mẫu (một hàm `parse_*` thuần + một hàm `fetch_*`), nối vào chuỗi dự phòng trong `pipeline.collect_real`.
   Chuỗi dự phòng hiện tại — chỉ số: Vietcap → DNSE Entrade → VNDirect dchart → VNDirect FInfo; cổ phiếu: Vietcap → DNSE Entrade → VNDirect FInfo (giá đã điều chỉnh).
4. Cập nhật mục “Nguồn dữ liệu” ở `site/content/pages.yaml` và `NOTICE`.

Nguồn có hợp đồng dành cho khi mở rộng: SSI FastConnect Data, DNSE LightSpeed (cần tài khoản), hoặc gói dữ liệu của FiinGroup, Vietstock.

## 6. Việc định kỳ làm tay

| Việc | Tần suất | Tệp |
|---|---|---|
| Cập nhật lãi suất tiền gửi tham chiếu, kèm nguồn và ngày | hằng quý hoặc khi lãi suất đổi | `config/reference.yaml` → `deposit_now` |
| Đối chiếu bảng thuế với văn bản mới | khi có luật, nghị định, thông tư mới | `config/reference.yaml` → `taxes` |
| Soát lại câu chữ các bài kiến thức có số liệu thuế | cùng lúc với bảng thuế | `site/content/articles.yaml` |
| Nâng phiên bản thư viện, chạy `npm audit` | hằng quý | `requirements*.txt`, `tools/vendor_build/package.json` |

## 7. Tên miền riêng và chuyển nơi lưu trữ

- **Tên miền riêng trên GitHub Pages:** Settings → Pages → Custom domain; đặt biến kho `SITE_URL` (Settings → Secrets and variables → Actions → Variables) thành `https://tenmien.vn/`; thêm tệp `CNAME` bằng cách đặt nội dung vào `site/` nếu cần.
- **Chuyển sang Cloudflare Pages** (nên làm trước khi bật kiếm tiền, vì điều khoản GitHub Pages không dành cho website thương mại quy mô lớn): bản dựng là thư mục tĩnh `build/site`, đẩy thẳng lên bằng `wrangler pages deploy build/site`. Chuỗi cộng dồn nằm ở `data/store/` của bản đang chạy; tải về làm `--prev` cho lượt sau.

## 8. Chạy trên máy cá nhân (không cần GitHub)

```bash
dautu build --mode real --prev build/site --out build/site.new && rm -rf build/site && mv build/site.new build/site
```

Máy ở Việt Nam thường gọi được mọi nguồn. Có thể đặt lịch bằng Task Scheduler (Windows) hoặc cron.

## 9. Bản xem trong Claude (Artifact)

```bash
dautu build --mode demo --standalone --no-repo-link --snapshot --hide-demo --out build/artifact
```

Bản này chỉ gồm `index.html`, `assets/app.css`, `assets/app.js` và `data/*.json`; thư viện biểu đồ nạp từ jsDelivr đúng phiên bản đã ghim, kèm mã băm toàn vẹn. Khi website đã có dữ liệu thật, nhờ Claude dựng lại bản này từ dữ liệu thật và xuất bản đè lên cùng Artifact.
