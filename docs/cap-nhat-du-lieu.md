# Cập nhật số liệu tự động

Website `dautu.dulieuphantich.com` hiện chạy bằng số liệu đã đối chiếu trong `config/snapshot.yaml`.
Một lượt cập nhật theo lịch (Claude, 2 lần mỗi ngày giao dịch, 10:37 và 17:37 giờ Việt Nam) tra số liệu mới,
nạp bằng lệnh `snapshot-update`, rồi đẩy tệp lên nhánh `main`. Cloudflare tự dựng lại site, kiểm thử không đạt thì giữ bản cũ.

## Lượt nào lấy gì

| Lượt | Lấy | Ghi chú |
|---|---|---|
| 10:37 | Vàng miếng SJC (mua/bán, đồng/lượng), vàng thế giới (USD/ounce), tỷ giá USD Vietcombank | Không thêm phiên chứng khoán |
| 17:37 | Phiên vừa đóng cửa + vàng, USD buổi chiều | Phiên HOSE đóng 14:45, bản tin ra khoảng 15:30–17:30 |

Ngày nghỉ (lễ, Tết) không có phiên: không thêm phiên, chỉ cập nhật vàng/USD nếu có bảng giá mới.

## Quy tắc số liệu

1. **Chỉ nhập số đã đối chiếu**: mỗi số phải khớp ở ít nhất hai nguồn độc lập, hoặc một nguồn chính thức
   (HOSE, HNX, SJC, Vietcombank). Nguồn lệch nhau thì **để trống**, ghi lý do trong `sources`. Không ước lượng, không làm tròn.
2. **Đúng năm, đúng ngày**: kết quả tìm kiếm hay lẫn bài của năm trước. Bài phải ghi rõ ngày của năm hiện tại.
3. **Tự kiểm**: VN-Index phiên mới trừ phiên trước phải bằng mức thay đổi bài báo đưa (lệch ≤ 0,01 điểm); tương tự VN30, HNX, UPCoM.
4. **Đơn vị**: vàng SJC tính bằng đồng/lượng (vd. 135500000), không phải triệu hay đồng/chỉ. USD là đồng/USD.
   `value` (giá trị khớp lệnh HOSE, **không gồm thoả thuận**) và `foreign` (khối ngoại ròng trên **HOSE**) tính bằng tỷ đồng.
   `adv/dec/unch` là số mã tăng/giảm/đứng giá **trên HOSE** (không phải toàn thị trường).

## Bản vá JSON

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

## Lệnh

```bash
pip install -r requirements-dev.txt && pip install -e . --no-deps
python -m dautu.cli snapshot-update --patch patch.json --dry-run   # kiểm tra
python -m dautu.cli snapshot-update --patch patch.json             # ghi config/snapshot.yaml
python -m pytest -q tests/test_snapshot.py tests/test_sitegen.py   # nhanh, không gọi mạng
```

Lệnh từ chối ghi (mã thoát 2) nếu: phiên rơi vào cuối tuần, VN-Index đổi quá ±7%, số sai đơn vị,
giá mua lớn hơn giá bán, hoặc dải giá không khớp phiên cuối. Khi bị từ chối: tra lại, không ép số cho qua.

## Đẩy lên và kiểm tra

Đẩy đúng một tệp `config/snapshot.yaml` lên `Alexvnn295/dautu-site`, nhánh `main`, thông điệp
`Số liệu <ngày>: <tóm tắt>`. Khoảng 10 phút sau, `https://dautu.dulieuphantich.com/data/meta.json` phải có
`snapshot.asof` bằng ngày mới. Nếu sau 20 phút vẫn chưa đổi: báo lại, không đẩy thêm commit để "thử".
