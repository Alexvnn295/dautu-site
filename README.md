# Đầu Tư Tỉnh Táo (`dautu-site`)

> **Nhóm:** Hệ sinh thái dulieuphantich.com (`dlpt-`) · **Tên chuẩn:** `dlpt-dautu-site` (tên hiện tại: `dautu-site`) · **Quyền:** public, giấy phép MIT · **Triển khai:** Cloudflare Workers tại `dautu.dulieuphantich.com`

Website dữ liệu và công cụ để so sánh **cổ phiếu, quỹ mở và các kênh đầu tư tại Việt Nam** (tiền gửi, vàng, đô la, Bitcoin), kèm pipeline Python tự cập nhật mỗi ngày bằng GitHub Actions.

> Tên “Đầu Tư Tỉnh Táo” là tên tạm, đổi trong `config/site.yaml`.

## Nguyên tắc không được phá

1. **Không khuyến nghị mua, bán, nắm giữ chứng khoán trên website công khai.** Theo Luật Chứng khoán, đó là hoạt động tư vấn đầu tư chứng khoán và cần giấy phép của Ủy ban Chứng khoán Nhà nước. Website chỉ có dữ liệu, công cụ tính, kiến thức và phương pháp. Bộ lọc `src/dautu/compliance.py` quét mọi tệp trước khi xuất bản; có vi phạm thì lượt xuất bản dừng.
2. **Thiếu dữ liệu thì để trống.** Pipeline không ước đoán để lấp chỗ trống. Không lấy đủ dữ liệu cốt lõi thì giữ nguyên bản đang chạy.
3. **Dữ liệu mẫu luôn có nhãn.** Bản dựng `--mode demo` hiện dải “Dữ liệu mẫu” trên mọi trang.
4. **Không theo dõi người xem.** Phông chữ, thư viện biểu đồ tự host; danh mục cá nhân chỉ lưu trong trình duyệt của người dùng.

## Website có gì

| Trang | Nội dung |
|---|---|
| Tổng quan | “100 triệu gửi vào mỗi kênh, nay thành bao nhiêu”, chỉ số thị trường, độ rộng |
| Kênh đầu tư | Lợi nhuận 1/3/5/10 năm, biến động, sụt giảm sâu nhất, từng năm, tương quan, thuế theo kênh |
| Quỹ mở | Bảng lọc/sắp xếp, so sánh tối đa 4 quỹ, trang chi tiết (NAV, từng năm, phân phối lợi nhuận 1 năm, danh mục) |
| Cổ phiếu | Bộ lọc theo ngành, P/E, ROE, thanh khoản, MA200; vị trí phần trăm trong nhóm; trang chi tiết |
| Công cụ | Lãi kép, mua định kỳ trên số liệu quá khứ, phí và thuế một vòng mua bán, mục tiêu tích luỹ |
| Danh mục | Sổ ghi tài sản riêng tư (lưu trên trình duyệt), tỷ trọng so với mục tiêu, sao lưu/khôi phục |
| Kiến thức | 12 bài giải thích khái niệm, có bản HTML tĩnh cho máy tìm kiếm |
| Trạng thái dữ liệu | Mỗi bộ số liệu mới đến ngày nào, lấy từ đâu, cảnh báo chất lượng |

## Kiến trúc

```
nguồn dữ liệu ──▶ sources/*  ──▶ validate ──▶ analytics/* ──▶ gói JSON ──▶ sitegen ──▶ build/site
(Vietcap, Fmarket…)  (đọc + chuẩn hoá)  (loại chuỗi lỗi)  (chỉ số, bảng)   (data/*.json)  (HTML + JS)
                         ▲                                                                   │
                     http.Fetcher: giãn cách, thử lại, ngắt mạch, ngân sách thời gian        ▼
                                                                       compliance + check_links → xuất bản
```

- `src/dautu/sources/` — mỗi nguồn một cặp `parse_*` (thuần, có kiểm thử) và `fetch_*` (gọi mạng). Mỗi bộ dữ liệu có nguồn dự phòng.
- `src/dautu/analytics/core.py` — hàm thuần: lợi nhuận, CAGR, biến động, sụt giảm, Sharpe, beta, XIRR, mua định kỳ.
- `src/dautu/analytics/tables.py` — bảng quỹ, bảng cổ phiếu, chỉ số bình quân nhóm quỹ, gói so sánh kênh.
- `src/dautu/pipeline.py` — thu thập thật (`collect_real`) và dựng gói JSON (`analyze`).
- `src/dautu/demo.py` — bộ dữ liệu mẫu cố định hạt giống.
- `src/dautu/sitegen.py` — dựng website tĩnh; `site/` chứa mẫu HTML, CSS, JS, nội dung.
- `site/assets/js/` — ứng dụng một trang, JavaScript thuần, điều hướng bằng `#tên-trang`; `finance.js` dùng cùng công thức với Python và được đối chiếu tự động.

## Chạy trên máy

Cần Python 3.11+ (đã kiểm thử 3.13) và Node 20+.

```bash
python -m pip install -r requirements-dev.txt && python -m pip install -e . --no-deps
npm ci --prefix tools/vendor_build && python tools/vendor.py     # thư viện biểu đồ + phông chữ tự host

dautu build --mode demo --out build/site      # dữ liệu mẫu, không cần mạng
python -m http.server -d build/site 8000      # mở http://localhost:8000

dautu build --mode real --out build/site      # dữ liệu thật (máy phải gọi được các nguồn)
dautu check --dir build/site                  # soát lại bản đã dựng
```

Mã thoát của `dautu build`: `0` xong · `2` không đủ dữ liệu để xuất bản · `3` vi phạm bộ lọc tuân thủ hoặc hỏng liên kết.

## Kiểm thử

```bash
python -m pytest -q --ignore=tests/e2e -W error    # đơn vị + tích hợp + đối chiếu Python↔JavaScript (không gọi mạng)
python -m playwright install chromium               # một lần
python -m pytest -q tests/e2e                       # giao diện bằng trình duyệt thật + trợ năng WCAG AA
```

Chi tiết phạm vi và kết quả: [docs/KIEM-THU.md](docs/KIEM-THU.md).

## Triển khai (Cloudflare Workers, chính thức)

Website chạy tại **https://dautu.dulieuphantich.com** (Cloudflare Workers, chỉ tài nguyên tĩnh, gói miễn phí).
Trang chủ tên miền `dulieuphantich.com` nằm ở thư mục `portal/` (Worker riêng tên `dulieuphantich`).

1. Cloudflare → **Workers & Pages → Create → Import a repository** → chọn `Alexvnn295/dautu-site`, nhánh `main`.
2. Tên Worker: `dautu` (phải khớp `wrangler.jsonc`). **Build command:** `bash tools/cloudflare_build.sh`.
   **Deploy command:** `npx wrangler deploy`. Thư mục gốc: để trống.
3. **Deploy.** Lần đầu, Cloudflare tự tạo DNS và chứng chỉ cho `dautu.dulieuphantich.com` (khai báo trong `routes`).
4. Từ đó mỗi commit lên `main` tự dựng lại. Kiểm thử hoặc bộ soát không đạt → không triển khai, bản cũ giữ nguyên.

`tools/cloudflare_build.sh` cài đặt → chạy kiểm thử (không gọi mạng) → dựng bản số liệu nhập tay (`config/snapshot.yaml`,
ẩn dữ liệu mẫu) → soát liên kết → ghi `_headers` (CSP chỉ cho phép tệp của chính website, xem `tools/cf_headers.py`).
Biến tuỳ chọn: `SITE_URL`, `BUILD_MODE=real`, `SKIP_TESTS=1`.

## Triển khai dự phòng (GitHub Pages)

1. Đẩy mã lên nhánh `main` của kho **public** (GitHub Pages miễn phí cần kho public).
2. Vào **Actions**, chạy tay workflow **“Thăm dò nguồn dữ liệu”** để biết nguồn nào gọi được từ máy GitHub.
3. Chạy tay **“Cập nhật dữ liệu và xuất bản”**. Workflow tạo nhánh `gh-pages`.
4. **Settings → Pages → Build and deployment → Deploy from a branch → `gh-pages` / root → Save.**
5. Từ đó workflow tự chạy 18:40 và 09:10 (giờ Việt Nam) các ngày làm việc.

Vận hành, xử lý sự cố, đổi tên miền: [docs/VAN-HANH.md](docs/VAN-HANH.md).

## Cấu hình

- `config/site.yaml` — tên, đường dẫn, rổ cổ phiếu, mốc bắt đầu so sánh kênh, và phần `monetization` (đo lượt xem, liên kết giới thiệu; **tắt hết theo mặc định**).
- `config/reference.yaml` — số liệu tham chiếu cập nhật tay, mỗi mục có nguồn và ngày đối chiếu: lãi suất tiền gửi hiện hành, bảng thuế, mặc định của công cụ tính.
- `site/content/*.yaml` — bài kiến thức và các trang thông tin.

Lộ trình kiếm tiền và ranh giới pháp lý: [docs/KIEM-TIEN-PHAP-LY.md](docs/KIEM-TIEN-PHAP-LY.md).

## Giấy phép và dữ liệu

Mã nguồn: MIT (xem `LICENSE`). Ghi công và điều kiện về dữ liệu: `NOTICE`. **Giấy phép MIT không bao gồm dữ liệu thị trường**; quyền đối với dữ liệu thuộc về từng nguồn.

Website cung cấp thông tin để tham khảo, không phải lời khuyên đầu tư, thuế hay pháp lý.
