"""Nguồn giá cổ phiếu/chỉ số: Vietcap (VCI), DNSE Entrade, VNDirect (dchart và FInfo).

Mỗi nguồn gồm hàm ``parse_*`` thuần (kiểm thử bằng fixture) và hàm ``fetch_*`` mỏng gọi mạng.
Quy ước đầu ra: DataFrame cột ``date, open, high, low, close, volume``; giá cổ phiếu tính bằng đồng,
chỉ số tính bằng điểm.

Điểm cuối và cấu trúc phản hồi tham khảo từ các dự án mã nguồn mở vnstock-js (Apache-2.0),
vn-finance-mentor (MIT), lotusmarket (MIT) và dlck-vn (MIT) — xem NOTICE.
"""
from __future__ import annotations

import math
import time

import pandas as pd

from ..http import FetchError, Fetcher

VCI_BASE = "https://trading.vietcap.com.vn"
VCI_IQ = "https://iq.vietcap.com.vn/api/iq-insight-service"
VCI_HEADERS = {"Content-Type": "application/json", "Origin": VCI_BASE, "Referer": VCI_BASE + "/"}
VCI_INDEX = {"VNINDEX": "VNINDEX", "VN30": "VN30", "HNX": "HNXIndex", "UPCOM": "HNXUpcomIndex"}
ENTRADE = "https://services.entrade.com.vn/chart-api/v2/ohlcs"
VND_DCHART = "https://dchart-api.vndirect.com.vn/dchart/history"
VND_FINFO = "https://api-finfo.vndirect.com.vn/v4"
VND_FINFO_INDEX = {"VNINDEX": "VNINDEX", "VN30": "VN30", "HNX": "HNX", "UPCOM": "UPCOM"}   # mã chỉ số phía VNDirect
COLS = ["date", "open", "high", "low", "close", "volume"]
VN_TZ = "Asia/Ho_Chi_Minh"


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Bỏ dòng thiếu ngày/giá, giá ≤ 0 và ngày trùng (giữ dòng sau); xếp theo ngày."""
    df = df.dropna(subset=["date", "close"])
    df = df[df["close"] > 0].drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
    return df[COLS]


def _frame(t, o, h, l, c, v, scale: float = 1.0) -> pd.DataFrame:
    """Ghép các mảng song song thành bảng OHLCV sạch; ``t`` là epoch giây."""
    n = min(len(x) for x in (t, o, h, l, c, v))
    if n == 0:
        return pd.DataFrame(columns=COLS)
    ts = pd.to_datetime(pd.to_numeric(pd.Series(list(t)[:n]), errors="coerce"), unit="s", utc=True)
    df = pd.DataFrame({
        "date": ts.dt.tz_convert(VN_TZ).dt.tz_localize(None).dt.normalize(),
        "open": pd.to_numeric(pd.Series(list(o)[:n]), errors="coerce") * scale,
        "high": pd.to_numeric(pd.Series(list(h)[:n]), errors="coerce") * scale,
        "low": pd.to_numeric(pd.Series(list(l)[:n]), errors="coerce") * scale,
        "close": pd.to_numeric(pd.Series(list(c)[:n]), errors="coerce") * scale,
        "volume": pd.to_numeric(pd.Series(list(v)[:n]), errors="coerce"),
    })
    return _tidy(df)


# ------------------------------------------------------------------ Vietcap
def parse_vci_ohlc(payload) -> dict[str, pd.DataFrame]:
    """Phản hồi ``gap-chart``: danh sách ``{symbol, t[], o[], h[], l[], c[], v[]}`` (có thể bọc trong ``data``)."""
    if isinstance(payload, dict):
        payload = payload.get("data", [])
    out: dict[str, pd.DataFrame] = {}
    for item in payload or []:
        if not isinstance(item, dict) or not isinstance(item.get("c"), list):
            continue
        sym = str(item.get("symbol", "")).upper()
        out[sym] = _frame(item.get("t", []), item.get("o", []), item.get("h", []),
                          item.get("l", []), item.get("c", []), item.get("v", []))
    return out


def fetch_vci_ohlc(f: Fetcher, symbols: list[str], count_back: int) -> dict[str, pd.DataFrame]:
    """Lịch sử ngày cho nhiều mã trong một lần gọi. Tên chỉ số được đổi sang mã của Vietcap rồi đổi lại."""
    back = {VCI_INDEX.get(s, s).upper(): s for s in symbols}
    body = {"timeFrame": "ONE_DAY", "symbols": [VCI_INDEX.get(s, s) for s in symbols],
            "to": int(time.time()) + 86400, "countBack": int(count_back)}
    raw = f.request("vci_ohlc", VCI_BASE + "/api/chart/OHLCChart/gap-chart", method="POST",
                    json_body=body, headers=VCI_HEADERS)
    return {back.get(k, k): v for k, v in parse_vci_ohlc(raw).items() if len(v)}


def parse_vci_listing(payload) -> pd.DataFrame:
    """Danh mục mã (``/api/price/symbols/getAll``): mã, tên, sàn, loại."""
    rows = payload.get("data", []) if isinstance(payload, dict) else payload or []
    out = []
    for r in rows:
        if not isinstance(r, dict) or not r.get("symbol"):
            continue
        board = str(r.get("board") or r.get("exchange") or "").upper()
        out.append({
            "symbol": str(r["symbol"]).upper(),
            "name": r.get("organName") or r.get("organShortName") or r.get("companyName") or "",
            "exchange": {"HSX": "HOSE"}.get(board, board),
            "type": str(r.get("type") or "").upper(),
        })
    return pd.DataFrame(out, columns=["symbol", "name", "exchange", "type"])


def fetch_vci_listing(f: Fetcher) -> pd.DataFrame:
    return parse_vci_listing(f.request("vci_listing", VCI_BASE + "/api/price/symbols/getAll", headers=VCI_HEADERS))


def parse_symbols(payload) -> list[str]:
    """Danh sách mã từ ``getByGroup`` (mỗi phần tử là chuỗi hoặc ``{symbol: …}``)."""
    rows = payload.get("data", []) if isinstance(payload, dict) else payload or []
    out = [str(r.get("symbol") if isinstance(r, dict) else r).upper() for r in rows]
    return sorted({s for s in out if s and s != "NONE"})


def fetch_vci_group(f: Fetcher, group: str) -> list[str]:
    raw = f.request("vci_group", VCI_BASE + "/api/price/symbols/getByGroup", method="POST",
                    json_body={"group": group}, headers=VCI_HEADERS)
    return parse_symbols(raw)


_RATIO_KEYS = {
    "pe": ("pe", "priceToEarning", "priceToEarnings"),
    "pb": ("pb", "priceToBook"),
    "roe": ("roe",), "roa": ("roa",),
    "eps": ("eps", "epsTTM", "earningPerShare"),
    "bvps": ("bvps", "bookValuePerShare"),
    "market_cap": ("marketCap", "marketcap"),
    "dividend_yield": ("dividendYield", "dividend"),
    "debt_to_equity": ("debtToEquity", "de"),
    "net_margin": ("afterTaxProfitMargin", "netProfitMargin", "afterTaxMargin", "postTaxMargin"),
}


def _period(r: dict) -> tuple[int, int]:
    """(năm, kỳ) của một dòng chỉ số. Kỳ 1–4 là quý, 5 là cả năm (quy ước của Vietcap), 0 là không rõ."""
    def num(*keys) -> int:
        for k in keys:
            v = r.get(k)
            if isinstance(v, bool):
                continue
            if isinstance(v, (int, float)) and math.isfinite(v):
                return int(v)
            if isinstance(v, str) and v.strip().isdigit():
                return int(v)
        return 0
    return num("yearReport", "year"), num("quarter", "lengthReport")


def _recency(r: dict) -> tuple[int, int, bool]:
    """Khoá xếp hạng "mới nhất": dòng cả năm tính như hết quý 4; cùng thời điểm thì ưu tiên dòng theo quý."""
    y, q = _period(r)
    return y, min(q, 4), q != 5


def parse_vci_ratios(payload) -> dict:
    """Chỉ số tài chính kỳ gần nhất từ ``statistics-financial``. Chỉ nhận những trường nhận diện được.

    Phản hồi thật có dạng ``{"successful": true, "data": [{yearReport, quarter, pe, pb, roe, …}]}``; mỗi mã có
    cả dòng theo quý (``quarter`` 1–4, số liệu 4 quý gần nhất) lẫn dòng cả năm (``quarter`` = 5).
    """
    if isinstance(payload, dict) and payload.get("successful") is False:
        return {}
    rows = payload.get("data", payload) if isinstance(payload, dict) else payload
    if isinstance(rows, dict):
        rows = rows.get("content") or rows.get("items") or [rows]
    rows = [r for r in rows or [] if isinstance(r, dict)]
    if not rows:
        return {}
    latest = max(rows, key=_recency)
    lower = {str(k).lower(): v for k, v in latest.items()}
    out: dict = {}
    for name, keys in _RATIO_KEYS.items():
        for k in keys:
            v = lower.get(k.lower())
            if _is_num(v):
                out[name] = float(v)
                break
    y, q = _period(latest)
    if y:
        out["period"] = f"{y}Q{q}" if 1 <= q <= 4 else str(y)
    return out


def fetch_vci_ratios(f: Fetcher, symbol: str) -> dict:
    raw = f.request("vci_ratios", f"{VCI_IQ}/v1/company/{symbol}/statistics-financial", headers=VCI_HEADERS)
    if raw == {} or (isinstance(raw, dict) and raw.get("successful") is False):
        # Vietcap có lúc trả thân rỗng ``{}`` kèm mã 200 (dlck-vn coi là phản hồi sai hợp đồng, không thử lại):
        # báo thành lỗi để lượt chạy có ghi chú và pipeline dừng sớm, thay vì mất P/E, P/B trong im lặng.
        raise FetchError(f"vci_ratios: máy chủ trả phản hồi rỗng cho {symbol}")
    return parse_vci_ratios(raw)


# ------------------------------------------------------------------ DNSE Entrade
def parse_tv_ohlc(payload, scale: float = 1.0) -> pd.DataFrame:
    """Định dạng kiểu TradingView UDF ``{t[], o[], h[], l[], c[], v[]}`` — dùng cho Entrade và VNDirect."""
    if not isinstance(payload, dict) or not isinstance(payload.get("c"), list):
        return pd.DataFrame(columns=COLS)
    return _frame(payload.get("t", []), payload.get("o", []), payload.get("h", []),
                  payload.get("l", []), payload.get("c", []), payload.get("v", []), scale)


def fetch_entrade_ohlc(f: Fetcher, symbol: str, days: int, is_index: bool) -> pd.DataFrame:
    """Entrade trả giá cổ phiếu theo nghìn đồng → nhân 1000; chỉ số giữ nguyên."""
    now = int(time.time())
    params = {"from": now - days * 86400, "to": now + 86400, "symbol": symbol, "resolution": "1D"}
    raw = f.request("entrade_ohlc", f"{ENTRADE}/{'index' if is_index else 'stock'}", params=params)
    return parse_tv_ohlc(raw, 1.0 if is_index else 1000.0)


def fetch_vnd_ohlc(f: Fetcher, symbol: str, days: int, is_index: bool) -> pd.DataFrame:
    now = int(time.time())
    params = {"resolution": "D", "symbol": symbol, "from": now - days * 86400, "to": now + 86400}
    raw = f.request("vnd_ohlc", VND_DCHART, params=params,
                    headers={"Origin": "https://dchart.vndirect.com.vn", "Referer": "https://dchart.vndirect.com.vn/"})
    return parse_tv_ohlc(raw, 1.0 if is_index else 1000.0)


# ------------------------------------------------------------------ VNDirect FInfo
def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def parse_vnd_finfo(payload, is_index: bool = False) -> tuple[pd.DataFrame, int]:
    """Một trang ``stock_prices`` / ``vnmarket_prices`` của VNDirect FInfo → (bảng OHLCV, tổng số trang).

    Cổ phiếu: lấy giá ĐÃ ĐIỀU CHỈNH (``adOpen…adClose``), dòng nào thiếu thì dùng trọn bộ giá gốc của dòng đó;
    nguồn tính bằng nghìn đồng → nhân 1000; khối lượng là khớp lệnh (``nmVolume``).
    Chỉ số: ``open…close`` tính bằng điểm; khối lượng lấy ``accumulatedVol``, thiếu thì ``nmVolume``.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return pd.DataFrame(columns=COLS), 0
    scale = 1.0 if is_index else 1000.0
    out = []
    for r in payload["data"]:
        if not isinstance(r, dict):
            continue
        adjusted = not is_index and _is_num(r.get("adClose"))
        keys = ("adOpen", "adHigh", "adLow", "adClose") if adjusted else ("open", "high", "low", "close")
        o, h, l, c = (float(r[k]) * scale if _is_num(r.get(k)) else None for k in keys)
        vol = r.get("accumulatedVol") if is_index and _is_num(r.get("accumulatedVol")) else r.get("nmVolume")
        out.append({"date": str(r.get("date") or "")[:10], "open": o, "high": h, "low": l, "close": c,
                    "volume": float(vol) if _is_num(vol) else None})
    pages = payload.get("totalPages")
    pages = int(pages) if _is_num(pages) else 1
    if not out:
        return pd.DataFrame(columns=COLS), pages
    df = pd.DataFrame(out, columns=COLS)
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
    for col in COLS[1:]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return _tidy(df), pages


def fetch_vnd_finfo_ohlc(f: Fetcher, symbol: str, days: int, is_index: bool) -> pd.DataFrame:
    """Lịch sử ngày từ VNDirect FInfo — nguồn dự phòng sau cùng, cùng chữ ký với ``fetch_entrade_ohlc``."""
    start = (pd.Timestamp(time.time(), unit="s", tz=VN_TZ) - pd.Timedelta(days=days)).date().isoformat()
    entity = "vnmarket_prices" if is_index else "stock_prices"
    code = VND_FINFO_INDEX.get(symbol, symbol) if is_index else symbol
    parts, page, pages = [], 1, 1
    while page <= min(pages, 4):                              # 5000 dòng/trang: 4 trang là quá đủ cho 27 năm
        raw = f.request("vnd_finfo", f"{VND_FINFO}/{entity}",
                        params={"q": f"code:{code}~date:gte:{start}", "sort": "date:asc", "size": 5000, "page": page})
        df, pages = parse_vnd_finfo(raw, is_index)
        if df.empty:
            break
        parts.append(df)
        page += 1
    if not parts:
        return pd.DataFrame(columns=COLS)
    return _tidy(pd.concat(parts, ignore_index=True)) if len(parts) > 1 else parts[0]


# ------------------------------------------------------------------ dự phòng trên GitHub
VNSTOCK_JS_RAW = "https://raw.githubusercontent.com/ttqteo/vnstock-js/master/data"


def parse_symbols_json(payload) -> pd.DataFrame:
    """Danh mục mã kèm ngành từ bộ dữ liệu công khai của vnstock-js (dự phòng khi Vietcap không trả)."""
    out = []
    for r in payload or []:
        if not isinstance(r, dict):
            continue
        ex = str(r.get("exchange", "")).upper()
        ex = {"HSX": "HOSE"}.get(ex, ex)                      # bộ dữ liệu ghi sàn TP.HCM là HSX
        if ex not in ("HOSE", "HNX", "UPCOM") or not r.get("symbol") or len(str(r["symbol"])) != 3:
            continue                                          # bỏ mã huỷ niêm yết, trái phiếu, chứng quyền (8 ký tự)
        out.append({"symbol": str(r["symbol"]).upper(), "name": r.get("companyName", ""), "exchange": ex,
                    "sector": r.get("sector") or r.get("industry") or "", "icb": str(r.get("icbCode") or ""),
                    "vn30": bool(r.get("vn30"))})
    return pd.DataFrame(out, columns=["symbol", "name", "exchange", "sector", "icb", "vn30"])


def parse_ratios_json(payload) -> tuple[str, dict[str, dict]]:
    """Chỉ số cơ bản theo quý (ROE, ROA, biên lợi nhuận, đòn bẩy, số cổ phiếu) từ vnstock-js."""
    rows = payload.get("ratios", []) if isinstance(payload, dict) else []
    keep = {"roe": "roe", "roa": "roa", "grossMargin": "gross_margin", "ebitMargin": "ebit_margin",
            "debtToEquity": "debt_to_equity", "dividendYield": "dividend_yield", "shares": "shares",
            "period": "period"}
    out = {}
    for r in rows:
        sym = str(r.get("symbol", "")).upper()
        rec = {dst: r[src] for src, dst in keep.items() if r.get(src) is not None}
        if sym and rec:
            out[sym] = rec
    return str(payload.get("generatedAt", "")) if isinstance(payload, dict) else "", out


def fetch_symbols_json(f: Fetcher) -> pd.DataFrame:
    return parse_symbols_json(f.request("github_symbols", VNSTOCK_JS_RAW + "/symbols.json"))


def fetch_ratios_json(f: Fetcher) -> tuple[str, dict[str, dict]]:
    return parse_ratios_json(f.request("github_ratios", VNSTOCK_JS_RAW + "/ratios.json"))
