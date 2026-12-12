"""Kiểm tra chất lượng dữ liệu trước khi phân tích và kiểm tra cấu trúc gói JSON trước khi xuất bản.

Mức ``error``: chuỗi bị loại khỏi lượt chạy. Mức ``warn``: vẫn dùng nhưng ghi vào trang Trạng thái dữ liệu.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .model import Dataset

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DAILY_LIMIT = {"index": 0.08, "HOSE": 0.075, "HNX": 0.105, "UPCOM": 0.16, "stock": 0.16}


def _vn_pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}".replace(".", ",") + "%"


def _vn_date(d) -> str:
    return pd.Timestamp(d).strftime("%d/%m/%Y")


@dataclass
class Issue:
    level: str      # "error" | "warn"
    dataset: str
    key: str
    msg: str


def check_ohlc(key: str, df: pd.DataFrame, kind: str, today, dataset: str = "prices") -> list[Issue]:
    """Kiểm tra một bảng OHLCV: độ dài, thứ tự ngày, giá dương, biên độ ngày, độ mới, khoảng trống."""
    out: list[Issue] = []
    err = lambda m: out.append(Issue("error", dataset, key, m))   # noqa: E731
    warn = lambda m: out.append(Issue("warn", dataset, key, m))   # noqa: E731
    if df is None or len(df) < 30:
        err(f"quá ít quan sát ({0 if df is None else len(df)})")
        return out
    dates = pd.DatetimeIndex(df["date"])
    if not dates.is_monotonic_increasing or dates.has_duplicates:
        err("ngày không tăng dần hoặc bị trùng")
        return out
    close = df["close"].to_numpy(dtype=float)
    if not np.all(np.isfinite(close)) or np.any(close <= 0):
        err("có giá đóng cửa rỗng hoặc ≤ 0")
        return out
    if {"high", "low"} <= set(df.columns):
        hi, lo = df["high"].to_numpy(dtype=float), df["low"].to_numpy(dtype=float)
        bad = int(np.sum((hi < lo) | (close > hi * 1.005) | (close < lo * 0.995)))
        if bad > max(3, len(df) * 0.01):
            warn(f"{bad} phiên có giá cao/thấp/đóng cửa không khớp nhau")
    ret = np.abs(np.diff(close) / close[:-1])
    limit = DAILY_LIMIT.get(kind, DAILY_LIMIT["stock"])
    jumps = int(np.sum(ret > limit))
    if jumps:
        when = _vn_date(dates[1:][ret > limit][-1])
        warn(f"{jumps} phiên biến động quá biên độ {_vn_pct(limit)} (gần nhất {when}), có thể do điều chỉnh giá")
    age = (pd.Timestamp(today) - dates[-1]).days
    if age > 12:
        warn(f"dữ liệu cũ {age} ngày (phiên cuối {_vn_date(dates[-1])})")
    gaps = np.diff(dates.values).astype("timedelta64[D]").astype(int)
    if len(gaps) and gaps.max() > 16:
        warn(f"có khoảng trống {int(gaps.max())} ngày trong chuỗi")
    return out


def check_nav(key: str, s: pd.Series, today) -> list[Issue]:
    out: list[Issue] = []
    if s is None or len(s) < 2:
        return [Issue("error", "navs", key, "không có lịch sử NAV")]
    v = s.to_numpy(dtype=float)
    if not np.all(np.isfinite(v)) or np.any(v <= 0) or not s.index.is_monotonic_increasing:
        return [Issue("error", "navs", key, "NAV rỗng, ≤ 0 hoặc sai thứ tự ngày")]
    ret = np.abs(np.diff(v) / v[:-1])
    if np.any(ret > 0.12):
        out.append(Issue("warn", "navs", key, f"{int(np.sum(ret > 0.12))} kỳ NAV đổi quá 12%, cần kiểm tra chia tách hoặc điều chỉnh"))
    age = (pd.Timestamp(today) - s.index[-1]).days
    if age > 20:
        out.append(Issue("warn", "navs", key, f"NAV cũ {age} ngày"))
    return out


def cross_check(key: str, a: pd.Series, b: pd.Series, tol: float = 0.005) -> list[Issue]:
    """So hai nguồn trên 30 ngày chung gần nhất; lệch trung bình quá ``tol`` thì cảnh báo."""
    df = pd.concat([a, b], axis=1, join="inner", sort=True).sort_index().dropna().iloc[-30:]
    if len(df) < 5:
        return []
    diff = float(np.mean(np.abs(df.iloc[:, 0] / df.iloc[:, 1] - 1.0)))
    if diff > tol:
        return [Issue("warn", "cross", key, f"hai nguồn lệch nhau trung bình {_vn_pct(diff, 2)} trên {len(df)} phiên")]
    return []


def check_dataset(ds: Dataset) -> list[Issue]:
    today = ds.asof
    out: list[Issue] = []
    ex = dict(zip(ds.listing["symbol"], ds.listing["exchange"])) if len(ds.listing) else {}
    for key, df in ds.indices.items():
        out += check_ohlc(key, df, "index", today, "indices")
    for sym, df in ds.prices.items():
        out += check_ohlc(sym, df, ex.get(sym, "stock"), today)
    for fid, s in ds.navs.items():
        out += check_nav(str(fid), s, today)
    if ds.mode == "real":
        if not ds.indices:
            out.append(Issue("warn", "indices", "*", "không lấy được chỉ số nào"))
        if len(ds.funds) and len(ds.navs) < 0.7 * len(ds.funds):
            out.append(Issue("warn", "navs", "*", f"chỉ lấy được NAV của {len(ds.navs)}/{len(ds.funds)} quỹ"))
    return out


def drop_errors(ds: Dataset, issues: list[Issue]) -> int:
    """Loại các chuỗi mắc lỗi mức ``error`` để chúng không lọt vào phân tích. Trả về số chuỗi đã loại."""
    n = 0
    for i in issues:
        if i.level != "error":
            continue
        if i.dataset == "indices" and i.key in ds.indices:
            del ds.indices[i.key]
            n += 1
        elif i.dataset == "prices" and i.key in ds.prices:
            del ds.prices[i.key]
            n += 1
        elif i.dataset == "navs" and i.key.isdigit() and int(i.key) in ds.navs:
            del ds.navs[int(i.key)]
            n += 1
    return n


def check_packs(packs: dict[str, dict]) -> list[Issue]:
    """Kiểm tra cấu trúc và khoảng giá trị hợp lý của các gói JSON sắp xuất bản."""
    out: list[Issue] = []
    err = lambda k, m: out.append(Issue("error", "export", k, m))   # noqa: E731
    need = {"meta.json": ("mode", "asof", "generated_at", "site", "counts", "datasets"),
            "market.json": ("indices", "breadth", "spot"), "stocks.json": ("rows",),
            "funds.json": ("rows", "details"), "channels.json": ("channels", "years", "yearly", "months", "levels"),
            "reference.json": ("taxes",)}
    for name, keys in need.items():
        if name not in packs:
            err(name, "thiếu tệp")
            continue
        for k in keys:
            if k not in packs[name]:
                err(name, f"thiếu khoá {k}")
    if out:
        return out
    meta = packs["meta.json"]
    if meta["mode"] not in ("real", "demo") or not ISO_DATE.match(str(meta["asof"])):
        err("meta.json", "mode/asof không hợp lệ")
    for r in packs["stocks.json"]["rows"]:
        if not (r.get("price") and r["price"] > 0 and ISO_DATE.match(str(r.get("date")))):
            err("stocks.json", f"{r.get('symbol')}: giá/ngày không hợp lệ")
        for k, v in (r.get("ret") or {}).items():
            if v is not None and not (-0.995 < v < 100):
                err("stocks.json", f"{r.get('symbol')}: lợi nhuận {k} = {v} ngoài khoảng hợp lý")
    for r in packs["funds.json"]["rows"]:
        if not (r.get("nav") and r["nav"] > 0):
            err("funds.json", f"{r.get('code')}: NAV không hợp lệ")
        if r.get("mdd") is not None and not (-1 <= r["mdd"] <= 0):
            err("funds.json", f"{r.get('code')}: mức sụt giảm {r['mdd']} ngoài [-1, 0]")
    ch = packs["channels.json"]
    for key, vals in ch["yearly"].items():
        if len(vals) != len(ch["years"]):
            err("channels.json", f"{key}: số năm không khớp")
    for key, vals in ch["levels"].items():
        if len(vals) != len(ch["months"]):
            err("channels.json", f"{key}: số tháng không khớp")
    rows = packs["stocks.json"]["rows"]
    if len({r["symbol"] for r in rows}) != len(rows):
        err("stocks.json", "mã bị trùng")
    return out


def summarize(issues: list[Issue], limit: int = 80) -> dict:
    return {"errors": sum(i.level == "error" for i in issues), "warnings": sum(i.level == "warn" for i in issues),
            "items": [asdict(i) for i in issues[:limit]]}
