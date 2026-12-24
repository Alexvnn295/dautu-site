# Cập nhật số liệu tự động

Website `dautu.dulieuphantich.com` lấy số liệu **thẳng từ API công khai miễn phí**, không qua báo chí.

## Luồng chạy

1. Worker `dautu` có Cron Trigger (thứ Hai–thứ Sáu, giờ Việt Nam): **10:15** (giá vàng, tỷ giá trong phiên),
   **16:45** (sau đóng cửa), **21:15** (khối ngoại đã chốt). Mỗi lần gọi Deploy Hook của Workers Builds.
2. Cloudflare dựng lại từ nhánh `main`. Bước `python -m dautu.cli snapshot-fetch` trong `tools/cloudflare_build.sh`
   gọi các API dưới đây, đối chiếu chéo, rồi ghi `config/snapshot.yaml` của lượt dựng.
3. Trong giờ giao dịch (trước 15:30) API trả số tạm của phiên hôm nay: **không lấy** phiên hôm nay, và bỏ nó khỏi bản gốc nếu lần dựng trước đã lưu.
   Lượt 10:15 chỉ cập nhật vàng, tỷ giá; phiên hôm nay vào từ lượt 16:45.
4. Nguồn nào lỗi hoặc hai nguồn lệch nhau → bỏ mục đó, giữ số đã kiểm duyệt trong repo. Kiểm thử không đạt → giữ bản đang chạy.

Lịch sử phiên được dựng lại mỗi lần từ 40 ngày gần nhất của API (khoảng 28 phiên). Mỗi bản dựng còn xuất `/data/snapshot.json`; lần dựng sau
lấy bản đó làm gốc (nếu hợp lệ và không cũ hơn repo), nhờ vậy giữ được mốc so sánh giá vàng (`ref` = giá ngày hôm trước)
mà không cần ghi ngược vào repo. Thay đổi giá vàng chỉ tính khi lần lưu trước cách không quá 4 ngày; không có mốc thì để trống.
Muốn lưu một mốc vào repo: chạy `snapshot-fetch` ở máy có Internet rồi commit `config/snapshot.yaml`.

## Nguồn

| Mục | Nguồn chính | Đối chiếu | Điều kiện nhận |
|---|---|---|---|
| VN-Index, VN30, HNX, UPCoM | VNDirect FInfo `v4/vnmarket_prices` | DNSE Entrade `chart-api/v2/ohlcs/index` | Lệch ≤ 0,01 điểm; VN-Index lệch thì bỏ cả phiên |
| Giá trị khớp lệnh HOSE | FInfo `nmValue` (VNINDEX) | `accumulatedVal − ptValue` | Lệch ≤ 0,2% |
| Khối ngoại ròng HOSE | FInfo `v4/foreigns` `netVal` | `buyVal − sellVal` cùng bản ghi | Lệch ≤ 1% |
| Số mã tăng/giảm/đứng giá | FInfo `advances/declines/noChange` | — | Có thể chênh vài mã so với báo chí (cách đếm mã của VNDirect) |
| Vàng miếng SJC | GiaVang.net `SJL1L10` | Bảo Tín Minh Châu | Giá bán lệch ≤ 1 triệu đồng/lượng |
| Vàng thế giới | gold-api.com `price/XAU` | — | 1.000–10.000 USD/ounce; thay đổi tính so với số đã lưu |
| Tỷ giá USD | Vietcombank `api/exchangerates` (chính thức) | — | — |

Lưu ý: các API chứng khoán và vàng là API công khai của doanh nghiệp, không có cam kết dịch vụ; chúng có thể đổi định dạng.
Khi đó `snapshot-fetch` báo lỗi và site giữ số cũ. Lãi suất tiền gửi vẫn nhập tay (không có API công khai ổn định).

## Danh mục cổ phiếu

Mã theo dõi nằm trong `config/watchlist.yaml` (rổ VN30 + mã thanh khoản hoặc vốn hoá lớn). Mỗi lần dựng, `stocks-fetch` lấy:

| Mục | Nguồn | Đối chiếu |
|---|---|---|
| Giá điều chỉnh 5 năm | DNSE Entrade | VNDirect FInfo `adClose` gần đây (≤ 0,5%) và một năm trước (≤ 2%); lệch → dùng chuỗi VNDirect, không có → bỏ mã |
| P/E, P/B, vốn hoá, cổ tức/giá | VNDirect FInfo `v4/ratios` (51006, 51012, 51003, 51033) | Quy về giá đóng cửa mới nhất |
| ROE, ROA, nợ/vốn | `ratios.json` của vnstock-js | — |
| Khối ngoại 20 phiên | VNDirect FInfo `v4/foreigns` | `buyVal − sellVal` |

Lấy được dưới 60% danh mục → dùng lại danh mục của bản đang chạy; không có cả hai → ẩn mục Cổ phiếu.
**Rà rổ VN30 mỗi tháng 1 và tháng 7** sau khi HOSE công bố: sửa `vn30`, `others`, `vn30_effective`, `reviewed`.
Cờ `vn30` trong dữ liệu vnstock-js đang cũ (còn DGC, PLX, TPB) nên không dùng.

## Lệnh

```bash
python -m dautu.cli snapshot-fetch --dry-run              # lấy, đối chiếu, in kết quả, không ghi tệp
python -m dautu.cli snapshot-fetch --save-patch patch.json # lấy và ghi config/snapshot.yaml, lưu bản vá để soát
python -m dautu.cli stocks-fetch --out build/stocks_pack.json # lấy danh mục cổ phiếu
python -m dautu.cli snapshot-update --patch patch.json    # nhập tay (dự phòng khi API hỏng)
```

## Dự phòng: nhập tay theo tin tức

Chỉ dùng khi API hỏng nhiều ngày. Các quy tắc dưới đây áp dụng cho số nhập tay.

### Quy tắc số liệu

1. **Chỉ nhập số đã đối chiếu**: mỗi số phải khớp ở ít nhất hai nguồn độc lập, hoặc một nguồn chính thức
   (HOSE, HNX, SJC, Vietcombank). Nguồn lệch nhau thì **để trống**, ghi lý do trong `sources`. Không ước lượng, không làm tròn.
2. **Đúng năm, đúng ngày**: kết quả tìm kiếm hay lẫn bài của năm trước. Bài phải ghi rõ ngày của năm hiện tại.
3. **Tự kiểm**: VN-Index phiên mới trừ phiên trước phải bằng mức thay đổi bài báo đưa (lệch ≤ 0,01 điểm); tương tự VN30, HNX, UPCoM.
4. **Đơn vị**: vàng SJC tính bằng đồng/lượng (vd. 135500000), không phải triệu hay đồng/chỉ. USD là đồng/USD.
   `value` (giá trị khớp lệnh HOSE, **không gồm thoả thuận**) và `foreign` (khối ngoại ròng trên **HOSE**) tính bằng tỷ đồng.
   `adv/dec/unch` là số mã tăng/giảm/đứng giá **trên HOSE** (không phải toàn thị trường).

### Bản vá JSON

```json
{
  "sessions": [{"date": "2026-12-22", "vnindex": 1620.12, "vn30": 1711.5, "hnx": 239.1, "upcom": 119.8,
                "value": 9500.25, "foreign": -120.4, "adv": 180, "dec": 150, "unch": 45}],
  "gold": {"buy": 131500000, "sell": 135500000, "chg_1d": 0, "date": "2026-12-22"},
  "gold_world": {"usd_oz": 3700, "chg_1d": 5, "date": "2026-12-22"},
  "usd": {"buy": 25850, "sell": 26260, "date": "2026-12-22"},
  "sources": ["… toàn bộ danh sách nguồn, thay cho danh sách cũ …"]
}
```

Chỉ đưa khoá nào có số mới. Phiên thiếu cột nào thì bỏ cột đó (không ghi `null`, không đoán).
`gold.chg_1d` là thay đổi giá bán so với lần niêm yết trước (đồng). `sources` thay **toàn bộ** danh sách: giữ các dòng cũ còn đúng.
Dải giá trên cùng (`indices`) được tính tự động từ hai phiên cuối, không sửa tay.

### Lệnh nhập tay

```bash
pip install -r requirements-dev.txt && pip install -e . --no-deps
python -m dautu.cli snapshot-update --patch patch.json --dry-run   # kiểm tra
python -m dautu.cli snapshot-update --patch patch.json             # ghi config/snapshot.yaml
python -m pytest -q tests/test_snapshot.py tests/test_sitegen.py   # nhanh, không gọi mạng
```

Lệnh từ chối ghi (mã thoát 2) nếu: phiên rơi vào cuối tuần, VN-Index đổi quá ±7%, số sai đơn vị,
giá mua lớn hơn giá bán, hoặc dải giá không khớp phiên cuối. Khi bị từ chối: tra lại, không ép số cho qua.

### Đẩy lên và kiểm tra

Đẩy đúng một tệp `config/snapshot.yaml` lên `Alexvnn295/dautu-site`, nhánh `main`, thông điệp
`Số liệu <ngày>: <tóm tắt>`. Khoảng 10 phút sau, `https://dautu.dulieuphantich.com/data/meta.json` phải có
`snapshot.asof` bằng ngày mới. Nếu sau 20 phút vẫn chưa đổi: báo lại, không đẩy thêm commit để "thử".
