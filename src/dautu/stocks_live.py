"""Danh mục cổ phiếu theo dõi bằng dữ liệu thật: lấy từ API công khai, đối chiếu, tính chỉ số, đóng gói JSON.

| Mục | Nguồn chính | Đối chiếu / dự phòng |
|---|---|---|
| Giá ngày đã điều chỉnh (5 năm) | DNSE Entrade, mỗi mã một lần gọi | VNDirect FInfo ``adClose`` ở hai mốc (mới nhất và khoảng một năm trước); lệch → lấy trọn chuỗi FInfo |
| P/E, P/B, vốn hoá, cổ tức/giá | VNDirect FInfo ``ratios`` (gộp nhiều mã một lần gọi), quy về giá đóng cửa mới nhất | — |
| ROE, ROA, nợ/vốn | Tệp công khai ``ratios.json`` của vnstock-js | — |
| Khối ngoại từng mã, 20 phiên | VNDirect FInfo ``foreigns`` | ``buyVal − sellVal`` cùng bản ghi |
| Tên, sàn, ngành | ``symbols.json`` của vnstock-js + bảng phân ngành dlck-vn | ``config/watchlist.yaml`` |

Mã nào không lấy được hoặc không đối chiếu được thì bỏ khỏi lượt đó, không điền số ước đoán. Thiếu quá nhiều mã thì
cả lượt bị từ chối và trang giữ bản đang chạy. Ý tưởng gộp nhiều nguồn và "lùi về bản lưu gần nhất" tham khảo
vn-market-data (MIT); mã ở đây tự viết.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import yaml

from . import industries
from .analytics import core as c
from .analytics import tables as t
from .http import FetchError, Fetcher
from .sources import live
from .sources import market as m

RATIO_CODES = {"51003": "market_cap", "51006": "pe", "51012": "pb", "51033": "dividend_yield"}
HISTORY_DAYS = 365 * 5 + 30
FOREIGN_SESSIONS = 20
MIN_SHARE = 0.6                    # cần lấy được ít nhất 60% danh mục mới thay bản đang chạy
TOL_PRICE = 0.005                  # 0,5% giữa hai nguồn giá đã điều chỉnh (làm tròn hai chữ số nghìn đồng)
TOL_PRICE_OLD = 0.02               # mốc một năm trước: hai nguồn có thể khác nhau chút ít khi điều chỉnh cổ tức
HNX_TO_HOSE = date(2026, 12, 28)   # toàn bộ cổ phiếu niêm yết HNX chuyển sang giao dịch tại HOSE từ ngày này
CHUNK = 50                         # số mã mỗi lần gọi gộp


def load_watchlist(root: Path) -> dict:
    """Đọc và kiểm tra ``config/watchlist.yaml``: mã 3 ký tự, không trùng, rổ VN30 đủ 30 mã."""
    w = yaml.safe_load((Path(root) / "config" / "watchlist.yaml").read_text(encoding="utf-8"))
    codes = [*w["vn30"], *w["others"]]
    bad = [s for s in codes if not (isinstance(s, str) and len(s) == 3 and s.isalnum() and s.isupper())]
    if bad:
        raise ValueError(f"watchlist: mã không hợp lệ {bad}")
    if len(set(codes)) != len(codes):
        raise ValueError(f"watchlist: mã bị trùng {sorted({s for s in codes if codes.count(s) > 1})}")
    if len(w["vn30"]) != 30:
        raise ValueError(f"watchlist: rổ VN30 có {len(w['vn30'])} mã")
    return {**w, "codes": codes, "names": w.get("names") or {}}


# ---------------------------------------------------------------- phân tích phản hồi
def parse_adj_closes(payload) -> dict[str, dict[str, float]]:
    """``stock_prices`` nhiều mã → {mã: {ngày: giá đóng cửa đã điều chỉnh, đồng}}."""
    out: dict[str, dict[str, float]] = {}
    for r in (payload or {}).get("data") or []:
        v = live._n(r.get("adClose"))
        d, s = str(r.get("date") or "")[:10], str(r.get("code") or "").upper()
        if v and v > 0 and len(d) == 10 and s:
            out.setdefault(s, {})[d] = v * 1000.0
    return out


def parse_ratios(payload) -> dict[str, dict[str, tuple[str, float]]]:
    """``ratios`` nhiều mã, nhiều ngày → {mã: {tên chỉ số: (ngày, giá trị)}} lấy ngày mới nhất."""
    out: dict[str, dict[str, tuple[str, float]]] = {}
    for r in (payload or {}).get("data") or []:
        name = RATIO_CODES.get(str(r.get("itemCode") or "").split(".")[0])
        v, d, s = live._n(r.get("value")), str(r.get("reportDate") or "")[:10], str(r.get("code") or "").upper()
        if name is None or v is None or len(d) != 10 or not s:
            continue
        cur = out.setdefault(s, {}).get(name)
        if cur is None or d > cur[0]:
            out[s][name] = (d, v)
    return out


def parse_foreign(payload) -> dict[str, dict[str, float]]:
    """``foreigns`` nhiều mã → {mã: {ngày: mua ròng, tỷ đồng}}; bản ghi tự mâu thuẫn thì bỏ."""
    out: dict[str, dict[str, float]] = {}
    for r in (payload or {}).get("data") or []:
        d, s = str(r.get("tradingDate") or "")[:10], str(r.get("code") or "").upper()
        net, b, x = live._n(r.get("netVal")), live._n(r.get("buyVal")), live._n(r.get("sellVal"))
        if net is None and b is not None and x is not None:
            net = b - x
        if net is None or len(d) != 10 or not s:
            continue
        if b is not None and x is not None and abs((b - x) - net) > max(1e8, abs(net) * 0.01):
            continue
        out.setdefault(s, {})[d] = round(net / 1e9, 3)
    return out


# ---------------------------------------------------------------- gọi mạng
def _paged(f: Fetcher, entity: str, q: str, sort: str, fields: str, size: int = 1000, max_pages: int = 6) -> dict:
    """Gộp các trang của một truy vấn FInfo thành một phản hồi duy nhất."""
    rows, page, pages = [], 1, 1
    while page <= min(pages, max_pages):
        raw = f.request("stocks_finfo", f"{m.VND_FINFO}/{entity}",
                        params={"q": q, "sort": sort, "size": size, "page": page, "fields": fields})
        rows += (raw or {}).get("data") or []
        n = (raw or {}).get("totalPages")
        pages = int(n) if isinstance(n, (int, float)) else 1
        page += 1
    if pages > max_pages:
        raise FetchError(f"{entity}: {pages} trang, vượt giới hạn {max_pages}")
    return {"data": rows}


def _chunks(xs: list[str], n: int = CHUNK) -> list[list[str]]:
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def _merge(parts: list[dict]) -> dict:
    out: dict = {}
    for p in parts:
        for k, v in p.items():
            out.setdefault(k, {}).update(v)
    return out


def _bulk(codes, issues, label, call):
    parts = []
    for ch in _chunks(codes):
        try:
            parts.append(call(",".join(ch)))
        except FetchError as e:
            issues.append(f"{label} ({ch[0]}…{ch[-1]}) lỗi: {e}")
    return _merge(parts)


def agrees(df: pd.DataFrame, ref: dict[str, float], today: date) -> bool | None:
    """So chuỗi giá với các mốc của nguồn thứ hai. ``None`` = không có mốc chung nào gần đây để so."""
    if df is None or df.empty or not ref:
        return None
    got = {d.date().isoformat(): float(v) for d, v in zip(df["date"], df["close"])}
    recent = False
    for d, v in ref.items():
        if d not in got:
            continue
        old = (today - date.fromisoformat(d)).days > 60
        recent = recent or not old
        if abs(got[d] / v - 1.0) > (TOL_PRICE_OLD if old else TOL_PRICE):
            return False
    return True if recent else None


def _trim(df: pd.DataFrame, today: date, closed: bool) -> pd.DataFrame:
    """Bỏ nến hôm nay khi phiên chưa chốt (API trả số tạm trong giờ giao dịch)."""
    if df is None or df.empty:
        return df
    lim = pd.Timestamp(today)
    return df[df["date"] <= lim] if closed else df[df["date"] < lim]


def collect(watch: dict, f: Fetcher, *, today: date | None = None, closed: bool | None = None) -> tuple[dict, list[str]]:
    """Lấy và đối chiếu dữ liệu thô. Trả ``({listing, prices, ratios, ratios_date, foreign, bench, sources}, issues)``."""
    if closed is None:
        closed = today is not None or live.session_closed()
    today = today or live.today_vn()
    codes, issues = list(watch["codes"]), []

    try:
        listing = m.fetch_symbols_json(f)
    except FetchError as e:
        listing = pd.DataFrame(columns=["symbol", "name", "exchange", "sector", "icb", "vn30"])
        issues.append(f"Danh mục mã lỗi: {e}")
    listing = industries.apply(listing[listing["symbol"].isin(codes)]) if len(listing) else listing
    known = set(listing["symbol"]) if len(listing) else set()
    extra = [{"symbol": s, **v} for s, v in watch["names"].items() if s in codes and s not in known]
    if extra:
        listing = pd.concat([listing, pd.DataFrame(extra)], ignore_index=True)

    if today >= HNX_TO_HOSE and len(listing):
        listing.loc[listing["exchange"] == "HNX", "exchange"] = "HOSE"

    fields = "code,date,adClose"
    recent = (today - timedelta(days=12)).isoformat()
    y0, y1 = (today - timedelta(days=370)).isoformat(), (today - timedelta(days=364)).isoformat()
    anchors = _merge([
        _bulk(codes, issues, "Mốc giá VNDirect", lambda q, a=a, b=b: parse_adj_closes(
            _paged(f, "stock_prices", f"code:{q}~date:gte:{a}~date:lte:{b}", "date:asc", fields)))
        for a, b in ((recent, today.isoformat()), (y0, y1))])
    if not closed:
        for s in anchors:
            anchors[s].pop(today.isoformat(), None)

    prices: dict[str, pd.DataFrame] = {}
    swapped, dropped, unchecked = [], [], []
    for s in codes:
        df = None
        try:
            df = _trim(m.fetch_entrade_ohlc(f, s, HISTORY_DAYS, False), today, closed)
        except FetchError:
            pass
        ok = agrees(df, anchors.get(s, {}), today)
        if ok is not True:
            try:
                alt = _trim(m.fetch_vnd_finfo_ohlc(f, s, HISTORY_DAYS, False), today, closed)
            except FetchError:
                alt = None
            if alt is not None and len(alt) >= 30:
                df = alt
                swapped.append(s)
            elif ok is False or df is None or df.empty:
                df = None
            else:
                unchecked.append(s)
        if df is None or len(df) < 30:
            dropped.append(s)
            continue
        prices[s] = df.reset_index(drop=True)
    if swapped:
        issues.append("Dùng chuỗi giá VNDirect thay DNSE cho: " + ", ".join(swapped))
    if dropped:
        issues.append("Bỏ khỏi lượt này vì thiếu dữ liệu hoặc hai nguồn lệch nhau: " + ", ".join(dropped))

    if unchecked:
        issues.append(f"Chỉ có một nguồn giá, chưa đối chiếu được: {len(unchecked)} mã")

    raw = _bulk(list(prices), issues, "Chỉ số định giá VNDirect", lambda q: parse_ratios(
        _paged(f, "ratios", f"code:{q}~itemCode:{','.join(RATIO_CODES)}~reportDate:gte:{(today - timedelta(days=8)).isoformat()}",
               "reportDate:desc", "code,itemCode,value,reportDate")))
    ratios = {s: rescale(raw.get(s, {}), prices[s]) for s in prices}
    ratios_date = max((d for r in raw.values() for d, _ in r.values()), default=None)
    fa_date = None
    try:
        fa_date, fa = m.fetch_ratios_json(f)
        for s in prices:
            rec = {k: v for k, v in fa.get(s, {}).items() if k in ("roe", "roa", "debt_to_equity", "period")}
            ratios[s].update(rec)
    except FetchError as e:
        issues.append(f"ROE, ROA lỗi: {e}")

    foreign = _bulk(list(prices), issues, "Khối ngoại VNDirect", lambda q: parse_foreign(
        _paged(f, "foreigns", f"code:{q}~tradingDate:gte:{(today - timedelta(days=45)).isoformat()}", "tradingDate:asc",
               "code,tradingDate,netVal,buyVal,sellVal")))
    if not closed:
        for s in foreign:
            foreign[s].pop(today.isoformat(), None)

    bench = None
    try:
        idx = _trim(m.fetch_entrade_ohlc(f, "VNINDEX", HISTORY_DAYS, True), today, closed)
        if len(idx) > 30:
            bench = c.clean(pd.Series(idx["close"].to_numpy(), index=pd.DatetimeIndex(idx["date"])))
    except FetchError as e:
        issues.append(f"VN-Index (để tính beta) lỗi: {e}")
    return {"listing": listing, "prices": prices, "ratios": ratios, "ratios_date": ratios_date, "fa_date": fa_date,
            "foreign": foreign, "bench": bench, "today": today, "unchecked": unchecked}, issues


def rescale(raw: dict[str, tuple[str, float]], df: pd.DataFrame) -> dict[str, float]:
    """Quy P/E, P/B, vốn hoá, cổ tức/giá từ giá của ngày báo cáo về giá đóng cửa mới nhất, để mọi cột cùng một ngày.

    P/E ≤ 0 (doanh nghiệp lỗ) và P/B ≤ 0 được bỏ trống: hai số đó không có nghĩa khi so sánh.
    """
    px = {d.date().isoformat(): float(v) for d, v in zip(df["date"], df["close"])}
    last = float(df["close"].iloc[-1])
    out = {}
    for name, (d, v) in raw.items():
        base = px.get(d)
        if base is None or not math.isfinite(v):
            continue
        k = last / base
        v = v / k if name == "dividend_yield" else v * k
        if name in ("pe", "pb") and v <= 0 or name == "dividend_yield" and v < 0:
            continue
        out[name] = v
    return out


# ---------------------------------------------------------------- đóng gói
def build(watch: dict, data: dict, rf: float) -> dict:
    """Tính bảng và chuỗi cho website: ``{"stocks": {...}, "series": {mã: {...}}}``."""
    rows = t.stock_rows(data["listing"], data["prices"], data["ratios"], data["bench"], rf)
    asof = max((r["date"] for r in rows), default=None)
    vn30, series = set(watch["vn30"]), {}
    for r in rows:
        s, df = r["symbol"], data["prices"][r["symbol"]]
        fr = sorted(data["foreign"].get(s, {}).items())[-FOREIGN_SESSIONS:]
        vol = df["volume"].fillna(0)
        base = float(vol.iloc[-21:-1].mean()) if len(vol) > 20 else 0.0
        r["vn30"] = s in vn30
        r["stale"] = r["date"] != asof                                   # mã tạm ngừng giao dịch hoặc nguồn chậm
        r["fr_1d"] = fr[-1][1] if fr and fr[-1][0] == r["date"] else None
        r["fr_20d"] = round(sum(v for _, v in fr), 2) if len(fr) >= FOREIGN_SESSIONS - 2 else None
        r["vol_x"] = round(float(vol.iloc[-1]) / base, 2) if base > 0 else None
        r["val_1d"] = round(float(vol.iloc[-1]) * r["price"] / 1e9, 2)
        r["spark"] = [int(round(x)) for x in df["close"].iloc[-20:]]
        days = [(d - pd.Timestamp("1970-01-01")).days for d in df["date"]]
        series[s] = {"t": days, "v": [int(round(x)) for x in df["close"]], "vol": [int(x / 1000) for x in vol.iloc[-250:]],
                     "fr": {"d": [d for d, _ in fr], "v": [round(v, 2) for _, v in fr]}}
    return {"stocks": {
        "asof": asof, "rows": rows, "ratios_date": data["ratios_date"], "fa_date": data["fa_date"],
        "notices": [n["text"] for n in watch.get("notices") or [] if data["today"] <= date.fromisoformat(str(n["until"]))],
        "reviewed": str(watch.get("reviewed") or ""), "vn30_effective": str(watch.get("vn30_effective") or ""),
        "source": "DNSE Entrade, " + ("đối chiếu VNDirect" if len(data["unchecked"]) < len(rows) / 2 else "lượt này chưa đối chiếu được với VNDirect"), "ratios_source": "VNDirect (P/E, P/B, vốn hoá, cổ tức) và Vietcap qua bộ dữ liệu vnstock-js (ROE, ROA)",
        "foreign_source": "VNDirect", "files": True}, "series": series}


def check(pack: dict, n_watch: int) -> list[str]:
    """Điều kiện để thay bản đang chạy; rỗng = đạt."""
    st, errs = pack.get("stocks") or {}, []
    rows = st.get("rows") or []
    if len(rows) < n_watch * MIN_SHARE:
        errs.append(f"chỉ có {len(rows)}/{n_watch} mã")
    live_rows = [r for r in rows if not r.get("stale")]
    if rows and len(live_rows) < len(rows) * 0.8:
        errs.append(f"chỉ {len(live_rows)}/{len(rows)} mã có giá ngày {st.get('asof')}")
    for r in rows:
        if not 500 <= r["price"] <= 1_000_000:
            errs.append(f"{r['symbol']}: giá {r['price']} đồng ngoài khoảng hợp lý")
        lim = {"HOSE": 0.07, "HNX": 0.10}.get(r.get("exchange"), 0.40)
        if abs(r["chg_1d"]) > max(lim + 0.005, 0.0) and abs(r["chg_1d"]) > 0.205:    # mã mới lên sàn có biên độ ±20% phiên đầu
            errs.append(f"{r['symbol']}: đổi {r['chg_1d']:.1%} trong một phiên")
        if r["symbol"] not in (pack.get("series") or {}):
            errs.append(f"{r['symbol']}: thiếu chuỗi giá")
    return errs


def previous(f: Fetcher, base_url: str) -> dict | None:
    """Bản danh mục đang chạy trên website, dùng khi lượt lấy mới không đạt."""
    base = base_url.rstrip("/")
    try:
        st = f.request("stocks_prev", f"{base}/data/stocks.json", params={"t": int(datetime.now().timestamp())})
        if not isinstance(st, dict) or not st.get("rows") or not st.get("files"):
            return None
        return {"stocks": st, "series": {r["symbol"]: f.request("stocks_prev", f"{base}/data/ma/{r['symbol']}.json") for r in st["rows"]}}
    except FetchError:
        return None


def apply(packs: dict, pack: dict) -> dict[str, str]:
    """Đưa danh mục thật vào các gói của bản dựng (sau khi đã ẩn dữ liệu mẫu); trả về tệp phụ ``data/ma/<mã>.json``."""
    st = pack["stocks"]
    packs["stocks.json"] = st
    meta = packs["meta.json"]
    meta["hidden"] = [h for h in meta.get("hidden", []) if h != "stocks"]
    meta.setdefault("counts", {})["stocks"] = len(st["rows"])
    meta.setdefault("datasets", {})["stocks"] = {"asof": st["asof"], "source": st["source"]}
    return {f"data/ma/{s}.json": json.dumps(v, ensure_ascii=False, separators=(",", ":")) for s, v in pack["series"].items()}
