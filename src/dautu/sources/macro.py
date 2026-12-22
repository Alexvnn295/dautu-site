"""Nguồn cho các kênh ngoài cổ phiếu/quỹ: vàng, tỷ giá, lãi suất, lạm phát, tài sản số.

- Vàng trong nước: Bảo Tín Minh Châu (API công khai), GiaVang.net; vàng thế giới: Yahoo Finance.
- Tỷ giá: Vietcombank (niêm yết trong ngày), Yahoo Finance (lịch sử USD/VND).
- Lãi suất tiền gửi và lạm phát theo năm: World Bank Open Data (giấy phép CC BY 4.0).
- Bitcoin: Binance public market data.
"""
from __future__ import annotations

import re
import time

import pandas as pd

from ..http import Fetcher

CHI_PER_LUONG = 10
BTMC_URL = "http://api.btmc.vn/api/BTMCAPI/getpricebtmc"
BTMC_KEY = "3kd8ub1llcg9t45hnoh8hmn7t5kc2v"  # khoá công khai BTMC cấp trong tài liệu API của họ
GIAVANG_URL = "https://api2.giavang.net/v1/gold/last-price"
VCB_URL = "https://www.vietcombank.com.vn/api/exchangerates"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
WORLDBANK_URL = "https://api.worldbank.org/v2/country/VNM/indicator/"
BINANCE_URL = "https://data-api.binance.vision/api/v3/klines"
WB_DEPOSIT_RATE = "FR.INR.DPST"       # Deposit interest rate (%)
WB_CPI = "FP.CPI.TOTL.ZG"             # Inflation, consumer prices (annual %)


def _num(v) -> float | None:
    """Đổi '25,130.00' hoặc 25130 thành số; không đọc được → None."""
    if isinstance(v, (int, float)):
        return float(v) if v == v else None
    if isinstance(v, str):
        t = v.replace(",", "").strip()
        try:
            return float(t) if t and t != "-" else None
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------ vàng
def parse_btmc(payload) -> list[dict]:
    """Bảng giá BTMC. Khoá mỗi dòng có dạng ``@n_12`` (tên), ``@pb_12`` (mua), ``@ps_12`` (bán) — đồng/chỉ."""
    data = ((payload or {}).get("DataList") or {}).get("Data") or []
    out = []
    for row in data if isinstance(data, list) else [data]:
        rec = {re.sub(r"^@|_\d+$", "", str(k)): v for k, v in (row or {}).items()}
        buy, sell = _num(rec.get("pb")), _num(rec.get("ps"))
        if not rec.get("n") or not buy or not sell:
            continue
        out.append({"name": str(rec["n"]).strip(), "buy": buy * CHI_PER_LUONG, "sell": sell * CHI_PER_LUONG,
                    "updated": str(rec.get("d") or "")})
    return out


def pick_sjc(items: list[dict]) -> dict | None:
    """Chọn dòng vàng miếng SJC trong bảng giá (đồng/lượng)."""
    for it in items:
        name = it["name"].upper()
        if "SJC" in name and "MIẾNG" in name:
            return it
    for it in items:
        if "SJC" in it["name"].upper():
            return it
    return None


def fetch_gold_btmc(f: Fetcher) -> list[dict]:
    return parse_btmc(f.request("gold_btmc", BTMC_URL, params={"key": BTMC_KEY}))


def parse_giavang(payload) -> list[dict]:
    """GiaVang.net → đồng/lượng (tự nhận đơn vị nguồn). Mã ``SJL1L10`` là vàng miếng SJC."""
    out = []
    for r in (payload or {}).get("data") or []:
        buy, sell = _num(r.get("buy")), _num(r.get("sell"))
        if not buy or not sell or not r.get("type_code", r.get("type")):
            continue
        code = str(r.get("type_code") or r.get("type"))
        vn = code not in ("XAUUSD", "USDX")
        if vn:                                  # API từng trả nghìn đồng/chỉ, nay trả đồng/lượng: tự nhận đơn vị
            from .live import to_dong_per_luong
            buy, sell = to_dong_per_luong(buy), to_dong_per_luong(sell)
            if not buy or not sell:
                continue
        out.append({"name": "Vàng miếng SJC" if code == "SJL1L10" else code, "code": code,
                    "buy": buy, "sell": sell, "updated": str(r.get("update_time") or r.get("date") or "")})
    return out


def fetch_gold_giavang(f: Fetcher) -> list[dict]:
    codes = ["XAUUSD", "SJL1L10"]
    url = GIAVANG_URL + "?" + "&".join(f"codes[]={c}" for c in codes)
    return parse_giavang(f.request("gold_giavang", url))


# ------------------------------------------------------------------ tỷ giá
def parse_vcb(payload) -> dict[str, dict]:
    """Tỷ giá niêm yết Vietcombank theo mã tiền tệ: mua tiền mặt, mua chuyển khoản, bán."""
    out = {}
    for r in (payload or {}).get("Data") or []:
        code = str(r.get("currencyCode") or "").upper()
        sell = _num(r.get("sell"))
        if code and sell:
            out[code] = {"cash": _num(r.get("cash")), "transfer": _num(r.get("transfer")), "sell": sell}
    return out


def fetch_fx_vcb(f: Fetcher, day: str) -> dict[str, dict]:
    return parse_vcb(f.request("fx_vcb", VCB_URL, params={"date": day}))


# ------------------------------------------------------------------ Yahoo / Binance / World Bank
def parse_yahoo_chart(payload) -> pd.Series:
    """Chuỗi giá đóng cửa từ Yahoo Finance chart API; ngày tính theo múi giờ của SÀN (``meta.exchangeTimezoneName``).

    Nến ngày của một cặp tỷ giá mở lúc 0 giờ London, tức 23:00 UTC hôm trước vào mùa hè: tính ngày theo UTC sẽ lùi
    cả chuỗi một ngày trong nửa năm. Thiếu tên múi giờ thì dùng ``meta.gmtoffset`` (giây), thiếu nữa thì dùng UTC.
    Hai nến rơi vào cùng một ngày sàn (nến đang chạy đè lên nến mở đầu ngày) thì giữ nến sau.
    """
    try:
        res = payload["chart"]["result"][0]
        ts, close = res["timestamp"], res["indicators"]["quote"][0]["close"]
    except (KeyError, IndexError, TypeError):
        return pd.Series(dtype=float)
    meta = res.get("meta") if isinstance(res.get("meta"), dict) else {}
    when = pd.to_datetime(pd.Series(ts), unit="s", utc=True)
    tz, offset = meta.get("exchangeTimezoneName"), meta.get("gmtoffset")
    try:
        local = when.dt.tz_convert(tz) if isinstance(tz, str) and tz else None
    except Exception:  # noqa: BLE001 — tên múi giờ lạ: lùi về gmtoffset/UTC
        local = None
    if local is None:
        shift = int(offset) if isinstance(offset, (int, float)) and not isinstance(offset, bool) and offset == offset else 0
        local = when + pd.Timedelta(seconds=shift)
    s = pd.Series(pd.to_numeric(pd.Series(close), errors="coerce").to_numpy(),
                  index=pd.DatetimeIndex(local.dt.tz_localize(None).dt.normalize()))
    s = s[(s > 0)].dropna()
    return s[~s.index.duplicated(keep="last")].sort_index().astype(float)


def fetch_yahoo(f: Fetcher, ticker: str, years: int = 25) -> pd.Series:
    """Lịch sử ngày theo khoảng ``period1``–``period2`` tường minh (cách các thư viện chuẩn vẫn gọi)."""
    now = int(time.time())
    return parse_yahoo_chart(f.request(f"yahoo_{ticker}", YAHOO_URL + ticker,
                                       params={"period1": now - int(years * 365.25 * 86400), "period2": now,
                                               "interval": "1d"}))


def parse_klines(payload) -> pd.Series:
    """Nến ngày Binance ``[openTime, open, high, low, close, …]`` → giá đóng cửa theo ngày UTC."""
    rows = [r for r in payload or [] if isinstance(r, list) and len(r) >= 5]
    s = pd.Series([_num(r[4]) for r in rows],
                  index=pd.to_datetime([r[0] for r in rows], unit="ms").normalize(), dtype=float)
    return s[s > 0].sort_index()


def fetch_btc(f: Fetcher, max_calls: int = 6) -> pd.Series:
    """Lịch sử BTC/USDT theo ngày, lùi dần từng 1000 nến."""
    parts, end = [], None
    for _ in range(max_calls):
        params = {"symbol": "BTCUSDT", "interval": "1d", "limit": 1000}
        if end:
            params["endTime"] = end
        chunk = f.request("btc_binance", BINANCE_URL, params=params)
        if not chunk:
            break
        parts.append(parse_klines(chunk))
        end = int(chunk[0][0]) - 1
        if len(chunk) < 1000:
            break
    if not parts:
        return pd.Series(dtype=float)
    s = pd.concat(parts)
    return s[~s.index.duplicated(keep="last")].sort_index()


def parse_worldbank(payload) -> dict[int, float]:
    """Chỉ tiêu theo năm của World Bank ``[meta, [{date, value}, …]]`` → ``{năm: giá trị %}``."""
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list) else []
    out = {}
    for r in rows:
        v = _num(r.get("value"))
        if v is not None and str(r.get("date", "")).isdigit():
            out[int(r["date"])] = v
    return dict(sorted(out.items()))


def fetch_worldbank(f: Fetcher, indicator: str) -> dict[int, float]:
    return parse_worldbank(f.request(f"worldbank_{indicator}", WORLDBANK_URL + indicator,
                                     params={"format": "json", "per_page": 100}))


def now_vn_date() -> str:
    return pd.Timestamp(time.time(), unit="s", tz="Asia/Ho_Chi_Minh").date().isoformat()
