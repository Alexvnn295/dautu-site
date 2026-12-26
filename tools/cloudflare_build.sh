#!/usr/bin/env bash
# Dựng website cho Cloudflare Workers (Workers Builds chạy tệp này mỗi lần có commit mới trên nhánh main).
#
# Thứ tự: cài đặt → kiểm thử (không gọi mạng) → dựng → soát liên kết → ghi tiêu đề bảo mật.
# Bước nào lỗi thì dừng: Cloudflare không triển khai, website giữ nguyên bản đang chạy.
#
# Biến môi trường (đặt ở Settings > Build > Variables and secrets nếu muốn đổi):
#   SITE_URL     URL gốc của website       (mặc định https://dautu.dulieuphantich.com/)
#   BUILD_MODE   preview = số liệu nhập tay trong config/snapshot.yaml, ẩn mọi dữ liệu mẫu (mặc định)
#                real    = tự thu thập dữ liệu thị trường (cần nguồn dữ liệu truy cập được từ máy dựng)
#   SKIP_TESTS   1 = bỏ qua kiểm thử (chỉ dùng khi cần sửa gấp)
#   LIVE_FETCH   0 = không lấy số liệu mới từ API công khai trước khi dựng (mặc định 1 = có lấy)
set -euo pipefail

SITE_URL="${SITE_URL:-https://dautu.dulieuphantich.com/}"
BUILD_MODE="${BUILD_MODE:-preview}"
OUT="build/site"

echo "== Cài đặt"
python --version
python -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt
python -m pip install --quiet --disable-pip-version-check -e . --no-deps
npm ci --prefix tools/vendor_build --omit=dev --no-audit --no-fund
python tools/vendor.py

if [ "${SKIP_TESTS:-0}" != "1" ]; then
  echo "== Kiểm thử"
  python -m pytest -q --ignore=tests/e2e -x
fi

if [ "${LIVE_FETCH:-1}" = "1" ] && [ "${BUILD_MODE}" != "real" ]; then
  echo "== Lấy số liệu cuối ngày từ API công khai (VNDirect, DNSE, GiaVang.net, BTMC, gold-api.com, Vietcombank)"
  # Nguồn lỗi hoặc lệch nhau → giữ nguyên config/snapshot.yaml đã kiểm duyệt trong repo, vẫn dựng bình thường.
  python -m dautu.cli snapshot-fetch --budget 120 --base-url "${SITE_URL%/}/data/snapshot.json" || echo "!! Không cập nhật được, dùng số liệu trong repo"
  echo "== Lấy danh mục cổ phiếu theo dõi (config/watchlist.yaml)"
  python -m dautu.cli stocks-fetch --budget 300 --base-url "${SITE_URL}" --out build/stocks_pack.json || echo "!! Danh mục cổ phiếu: không có lượt mới"
  echo "== Giá crypto (config/crypto.yaml): Binance, Coinbase, CoinGecko"
  python -m dautu.cli crypto-fetch --budget 90 --base-url "${SITE_URL}" --out build/crypto_pack.json || echo "!! Crypto: không có lượt mới"
  echo "== NAV quỹ mở: Fmarket"
  python -m dautu.cli funds-fetch --budget 240 --base-url "${SITE_URL}" --out build/funds_pack.json || echo "!! Quỹ mở: không có lượt mới"
  echo "== Bài đánh giá thị trường và lịch sử phiên"
  # Không đọc được các tuần đã đăng → lệnh trả lỗi, dừng bản dựng để không làm mất bài cũ (website giữ bản đang chạy).
  python -m dautu.cli weekly --stocks build/stocks_pack.json --base-url "${SITE_URL}" --out build/weekly.json
fi

echo "== Dựng (${BUILD_MODE}) cho ${SITE_URL}"
if [ "${BUILD_MODE}" = "real" ]; then
  python -m dautu.cli build --mode real --out "${OUT}" --site-url "${SITE_URL}" --budget 900
else
  python -m dautu.cli build --mode demo --snapshot --hide-demo --stocks build/stocks_pack.json --weekly build/weekly.json --crypto build/crypto_pack.json --funds build/funds_pack.json --out "${OUT}" --site-url "${SITE_URL}"
fi
python -m dautu.cli check --dir "${OUT}"

# Bản snapshot đầy đủ (kể cả mốc so sánh giá vàng) để lần dựng sau lấy làm gốc
python -c "import json,sys,yaml; json.dump(yaml.safe_load(open('config/snapshot.yaml',encoding='utf-8')), open(sys.argv[1],'w',encoding='utf-8'), ensure_ascii=False, default=str)" "${OUT}/data/snapshot.json"

echo "== Tiêu đề bảo mật"
python tools/cf_headers.py "${OUT}"

echo "== Xong: $(find "${OUT}" -type f | wc -l) tệp"
