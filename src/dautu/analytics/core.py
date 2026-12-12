"""Hàm phân tích thuần (không I/O): lợi nhuận, rủi ro, chỉ báo kỹ thuật, dòng tiền.

Quy ước chung
- Chuỗi giá/NAV là ``pd.Series`` có ``DatetimeIndex`` tăng dần, giá trị float > 0.
- Tỷ suất trả về ở dạng thập phân (0.12 = 12%).
- Thiếu dữ liệu thì trả ``None`` chứ không đoán.
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import Iterable, Sequence

import numpy as np
import pandas as pd

PERIODS: dict[str, pd.DateOffset] = {
    "1W": pd.DateOffset(weeks=1),
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "3Y": pd.DateOffset(years=3),
    "5Y": pd.DateOffset(years=5),
    "10Y": pd.DateOffset(years=10),
}
PERIOD_YEARS = {"3Y": 3, "5Y": 5, "10Y": 10}


# ------------------------------------------------------------------ chuẩn hoá
def clean(s: pd.Series) -> pd.Series:
    """Bỏ giá trị rỗng/≤0, bỏ ngày trùng (giữ bản cuối), sắp tăng dần, chuẩn hoá về 00:00."""
    s = pd.Series(s)
    if s.empty:
        return pd.Series(dtype=float)
    idx = pd.to_datetime(s.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    vals = pd.to_numeric(pd.Series(s.to_numpy(), index=idx.normalize()), errors="coerce")
    vals = vals[np.isfinite(vals.to_numpy(dtype=float)) & (vals.to_numpy(dtype=float) > 0)]
    vals = vals[~vals.index.duplicated(keep="last")].sort_index()
    return vals.astype(float)


def periods_per_year(s: pd.Series) -> int:
    """Suy ra tần suất từ khoảng cách trung vị giữa các quan sát: 252 (ngày), 52, 12, 4 hoặc 1."""
    if len(s) < 3:
        return 252
    gaps = np.diff(s.index.values).astype("timedelta64[D]").astype(float)
    med = float(np.median(gaps))
    if med <= 3:
        return 252
    if med <= 10:
        return 52
    if med <= 45:
        return 12
    if med <= 120:
        return 4
    return 1


def default_gap_days(s: pd.Series) -> int:
    """Độ trễ tối đa chấp nhận khi lấy quan sát 'gần nhất trước ngày X'."""
    return {252: 10, 52: 16, 12: 45, 4: 120, 1: 400}[periods_per_year(s)]


def asof(s: pd.Series, when, max_gap_days: int | None = None) -> tuple[pd.Timestamp, float] | None:
    """Quan sát gần nhất có ngày ≤ ``when``. ``None`` nếu không có hoặc cách xa hơn ``max_gap_days``."""
    when = pd.Timestamp(when).normalize()
    i = int(s.index.searchsorted(when, side="right")) - 1
    if i < 0:
        return None
    d = s.index[i]
    if max_gap_days is not None and (when - d).days > max_gap_days:
        return None
    return d, float(s.iloc[i])


def value_at(s: pd.Series, when, interpolate: bool = False) -> tuple[pd.Timestamp, float] | None:
    """Giá trị của chuỗi tại ngày ``when``.

    Mặc định là quan sát gần nhất có ngày ≤ ``when`` (quy ước của giá: ngày nghỉ lấy giá phiên trước).
    Với chuỗi thưa theo tháng, ``interpolate=True`` nội suy theo lãi kép giữa hai quan sát kề nhau, để một kỳ
    "5 năm" đúng là 5 năm chứ không kéo dài thêm tới gần một tháng.
    """
    when = pd.Timestamp(when).normalize()
    i = int(s.index.searchsorted(when, side="right")) - 1
    if i < 0:
        return None
    d0, v0 = s.index[i], float(s.iloc[i])
    if not interpolate or d0 == when or i + 1 >= len(s):
        return d0, v0
    d1, v1 = s.index[i + 1], float(s.iloc[i + 1])
    w = (when - d0).days / (d1 - d0).days
    return when, v0 * (v1 / v0) ** w


# ------------------------------------------------------------------ lợi nhuận
def period_returns(s: pd.Series, max_gap_days: int | None = None, interpolate: bool = False) -> dict[str, float | None]:
    """Lợi nhuận luỹ kế 1W…10Y và YTD tính tới quan sát cuối. Thiếu lịch sử → ``None``.

    ``interpolate`` chỉ nên bật cho chuỗi tháng (xem ``value_at``).
    """
    s = clean(s)
    out: dict[str, float | None] = {k: None for k in (*PERIODS, "YTD")}
    if len(s) < 2:
        return out
    end_d, end_v = s.index[-1], float(s.iloc[-1])
    gap = max_gap_days if max_gap_days is not None else default_gap_days(s)
    for name, off in PERIODS.items():
        anchor = end_d - off
        hit = value_at(s, anchor, True) if interpolate else asof(s, anchor, gap)
        if hit is not None and hit[0] < end_d:
            out[name] = end_v / hit[1] - 1.0
    hit = asof(s, pd.Timestamp(end_d.year - 1, 12, 31), max(gap, 10))
    if hit is not None:
        out["YTD"] = end_v / hit[1] - 1.0
    return out


def annualize(total_return: float | None, years: float) -> float | None:
    """Quy lợi nhuận luỹ kế về bình quân năm (lãi kép)."""
    if total_return is None or years <= 0 or total_return <= -1:
        return None
    return (1.0 + total_return) ** (1.0 / years) - 1.0


def cagr(s: pd.Series, min_years: float = 1.0) -> float | None:
    """Tăng trưởng kép bình quân năm trên toàn chuỗi. Dưới ``min_years`` năm → ``None``."""
    s = clean(s)
    if len(s) < 2:
        return None
    years = (s.index[-1] - s.index[0]).days / 365.25
    if years < min_years:
        return None
    return annualize(float(s.iloc[-1] / s.iloc[0]) - 1.0, years)


def calendar_year_returns(s: pd.Series) -> list[dict]:
    """Lợi nhuận theo năm dương lịch. Năm đầu (không có mốc cuối năm trước) và năm hiện tại gắn ``partial``."""
    s = clean(s)
    if len(s) < 2:
        return []
    last = s.groupby(s.index.year).last()
    last_dates = s.groupby(s.index.year).apply(lambda x: x.index[-1])
    first_year, end_year = int(s.index[0].year), int(s.index[-1].year)
    out = []
    for y in range(first_year, end_year + 1):
        if y not in last.index:
            continue
        if y == first_year:
            base, partial = float(s.iloc[0]), True
            if s.index[0] == last_dates[y]:
                continue
        elif (y - 1) in last.index:
            base, partial = float(last[y - 1]), False
        else:
            continue
        if y == end_year and last_dates[y] < pd.Timestamp(y, 12, 20):
            partial = True
        out.append({"year": y, "ret": float(last[y]) / base - 1.0, "partial": partial})
    return out


def rolling_returns(s: pd.Series, years: float = 1.0) -> pd.Series:
    """Lợi nhuận của mọi cửa sổ dài ``years`` năm kết thúc tại từng quan sát."""
    s = clean(s)
    if len(s) < 3:
        return pd.Series(dtype=float)
    gap = default_gap_days(s)
    months = int(round(years * 12))
    right = pd.DataFrame({"d0": s.index, "v0": s.to_numpy()})
    left = pd.DataFrame({"d": s.index, "v": s.to_numpy()})
    left["anchor"] = left["d"] - pd.DateOffset(months=months)
    m = pd.merge_asof(left.sort_values("anchor"), right, left_on="anchor", right_on="d0",
                      direction="backward", tolerance=pd.Timedelta(days=gap))
    m = m.dropna(subset=["v0"]).sort_values("d")
    return pd.Series((m["v"] / m["v0"] - 1.0).to_numpy(), index=pd.DatetimeIndex(m["d"]))


def rolling_stats(s: pd.Series, years: float = 1.0) -> dict | None:
    """Phân phối lợi nhuận các cửa sổ ``years`` năm: nhỏ nhất, tứ phân vị, lớn nhất, tỷ lệ dương."""
    r = rolling_returns(s, years)
    if len(r) < 12:
        return None
    q = np.quantile(r.to_numpy(), [0, 0.25, 0.5, 0.75, 1])
    return {"n": int(len(r)), "min": float(q[0]), "p25": float(q[1]), "median": float(q[2]),
            "p75": float(q[3]), "max": float(q[4]), "pct_positive": float((r > 0).mean())}


# ------------------------------------------------------------------ rủi ro
def simple_returns(s: pd.Series) -> pd.Series:
    return clean(s).pct_change().dropna()


def ann_vol(s: pd.Series, ppy: int | None = None, window: int | None = None) -> float | None:
    """Độ lệch chuẩn lợi nhuận log, quy năm. Cần ≥ 20 kỳ (≥ 8 với dữ liệu tháng trở lên)."""
    s = clean(s)
    ppy = ppy or periods_per_year(s)
    r = np.log(s).diff().dropna()
    if window:
        r = r.iloc[-window:]
    if len(r) < (20 if ppy >= 52 else 8):
        return None
    return float(r.std(ddof=1) * math.sqrt(ppy))


def drawdown_series(s: pd.Series) -> pd.Series:
    s = clean(s)
    return s / s.cummax() - 1.0


def max_drawdown(s: pd.Series) -> dict | None:
    """Mức sụt giảm lớn nhất từ đỉnh: độ sâu, ngày đỉnh, ngày đáy, ngày hồi phục (nếu có), mức sụt hiện tại."""
    s = clean(s)
    if len(s) < 2:
        return None
    dd = s / s.cummax() - 1.0
    t = int(np.argmin(dd.to_numpy()))
    peak_d = s.iloc[: t + 1].idxmax()
    after = s.iloc[t:]
    rec = after[after >= s.loc[peak_d]]
    return {
        "mdd": float(dd.iloc[t]),
        "peak": peak_d.date().isoformat(),
        "trough": s.index[t].date().isoformat(),
        "recovered": rec.index[0].date().isoformat() if len(rec) else None,
        "days_to_trough": int((s.index[t] - peak_d).days),
        "current": float(dd.iloc[-1]),
    }


def sharpe(s: pd.Series, rf_annual: float = 0.0, ppy: int | None = None) -> float | None:
    """Sharpe quy năm = (lợi nhuận kỳ TB − lãi suất phi rủi ro kỳ) / độ lệch chuẩn × √số kỳ."""
    s = clean(s)
    ppy = ppy or periods_per_year(s)
    r = s.pct_change().dropna()
    if len(r) < (20 if ppy >= 52 else 8):
        return None
    sd = float(r.std(ddof=1))
    if not sd > 1e-12:
        return None
    rf_p = (1.0 + rf_annual) ** (1.0 / ppy) - 1.0
    return float((r.mean() - rf_p) / sd * math.sqrt(ppy))


def sortino(s: pd.Series, rf_annual: float = 0.0, ppy: int | None = None) -> float | None:
    """Như Sharpe nhưng chỉ phạt biến động chiều giảm (so với lãi suất phi rủi ro)."""
    s = clean(s)
    ppy = ppy or periods_per_year(s)
    r = s.pct_change().dropna()
    if len(r) < (20 if ppy >= 52 else 8):
        return None
    ex = r - ((1.0 + rf_annual) ** (1.0 / ppy) - 1.0)
    down = float(np.sqrt(np.mean(np.minimum(ex.to_numpy(), 0.0) ** 2)))
    if not down > 1e-12:
        return None
    return float(ex.mean() / down * math.sqrt(ppy))


def beta_corr(s: pd.Series, bench: pd.Series, min_obs: int = 30) -> dict | None:
    """Beta và hệ số tương quan với chỉ số tham chiếu, tính trên các ngày chung."""
    a, b = clean(s), clean(bench)
    df = pd.concat([a, b], axis=1, join="inner", sort=True).sort_index().dropna()
    r = df.pct_change().dropna()
    if len(r) < min_obs:
        return None
    x, y = r.iloc[:, 1].to_numpy(), r.iloc[:, 0].to_numpy()
    vx = float(np.var(x, ddof=1))
    if not vx > 1e-16 or not float(np.std(y, ddof=1)) > 1e-12:
        return None
    return {"beta": float(np.cov(y, x, ddof=1)[0, 1] / vx), "corr": float(np.corrcoef(y, x)[0, 1]), "n": int(len(r))}


def month_end(s: pd.Series) -> pd.Series:
    """Giá trị cuối mỗi tháng (ngày ghi là ngày quan sát cuối của tháng)."""
    s = clean(s)
    if s.empty:
        return s
    key = s.index.to_period("M")
    last_idx = pd.Series(s.index, index=s.index).groupby(key).last()
    return s.loc[pd.DatetimeIndex(last_idx.to_numpy())]


# ------------------------------------------------------------------ chỉ báo
def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """RSI kiểu Wilder: khởi tạo bằng trung bình cộng ``n`` kỳ đầu, sau đó làm trơn đệ quy."""
    s = clean(s)
    v = s.to_numpy()
    out = np.full(len(v), np.nan)
    if len(v) <= n:
        return pd.Series(out, index=s.index)
    d = np.diff(v)
    gain, loss = np.where(d > 0, d, 0.0), np.where(d < 0, -d, 0.0)
    ag, al = gain[:n].mean(), loss[:n].mean()
    for i in range(n, len(v)):
        if i > n:
            ag = (ag * (n - 1) + gain[i - 1]) / n
            al = (al * (n - 1) + loss[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return pd.Series(out, index=s.index)


def range_position(s: pd.Series, window: int = 252) -> float | None:
    """Vị trí giá cuối trong biên độ thấp–cao của ``window`` phiên gần nhất (0 = đáy, 1 = đỉnh)."""
    s = clean(s).iloc[-window:]
    if len(s) < 20:
        return None
    lo, hi = float(s.min()), float(s.max())
    return None if hi <= lo else float((s.iloc[-1] - lo) / (hi - lo))


# ------------------------------------------------------------------ dòng tiền
def _to_date(d) -> date:
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return pd.Timestamp(d).date()


def xnpv(rate: float, flows: Sequence[tuple[date, float]]) -> float:
    d0 = flows[0][0]
    return sum(cf / (1.0 + rate) ** ((d - d0).days / 365.0) for d, cf in flows)


def xirr(flows: Iterable[tuple[object, float]]) -> float | None:
    """Tỷ suất hoàn vốn nội bộ quy năm cho dòng tiền không đều ngày (âm = bỏ ra, dương = thu về)."""
    fl = sorted(((_to_date(d), float(cf)) for d, cf in flows), key=lambda x: x[0])
    if len(fl) < 2 or not (any(cf < 0 for _, cf in fl) and any(cf > 0 for _, cf in fl)):
        return None
    if fl[-1][0] == fl[0][0]:
        return None
    lo, hi = -0.9999, 10.0
    f_lo, f_hi = xnpv(lo, fl), xnpv(hi, fl)
    while f_lo * f_hi > 0 and hi < 1e6:
        hi *= 10
        f_hi = xnpv(hi, fl)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = xnpv(mid, fl)
        if abs(f_mid) < 1e-9 or (hi - lo) < 1e-12:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def dca(s: pd.Series, amount: float, start=None, end=None, fee_rate: float = 0.0) -> dict | None:
    """Mô phỏng mua định kỳ hằng tháng ``amount`` tại quan sát đầu tiên của mỗi tháng.

    Trả về tổng vốn, giá trị cuối, lợi nhuận, XIRR và kết quả nếu bỏ cả cục từ đầu để so sánh.
    """
    s = clean(s)
    if start is not None:
        s = s[s.index >= pd.Timestamp(start)]
    if end is not None:
        s = s[s.index <= pd.Timestamp(end)]
    if len(s) < 2 or amount <= 0:
        return None
    firsts = s.groupby(s.index.to_period("M")).head(1)
    if firsts.index[-1] == s.index[-1] and len(firsts) > 1:
        firsts = firsts.iloc[:-1]
    net = amount * (1.0 - fee_rate)
    units = float((net / firsts).sum())
    invested = amount * len(firsts)
    last_d, last_v = s.index[-1], float(s.iloc[-1])
    value = units * last_v
    flows = [(d.date(), -amount) for d in firsts.index] + [(last_d.date(), value)]
    lump_value = invested * (1.0 - fee_rate) / float(firsts.iloc[0]) * last_v
    return {
        "n": int(len(firsts)), "invested": float(invested), "value": float(value),
        "total_return": float(value / invested - 1.0), "xirr": xirr(flows),
        "avg_cost": float(invested * (1.0 - fee_rate) / units),
        "first": firsts.index[0].date().isoformat(), "last": last_d.date().isoformat(),
        "lump_value": float(lump_value), "lump_return": float(lump_value / invested - 1.0),
    }


def compound_index(annual_rates: dict[int, float], start, end, base: float = 100.0) -> pd.Series:
    """Chỉ số tích luỹ cuối tháng khi gửi tiền theo lãi suất năm của từng năm (ghép lãi hằng tháng tương đương).

    Điểm đầu là ``base`` tại cuối tháng liền trước ``start``; tháng cuối tính theo số ngày thực tế tới ``end``.
    Năm chưa có số liệu dùng lãi suất của năm gần nhất trước đó.
    """
    end = pd.Timestamp(end).normalize()
    months = pd.period_range(pd.Timestamp(start), end, freq="M")
    idx = [(months[0] - 1).to_timestamp(how="end").normalize()]
    vals, v = [base], base
    for p in months:
        known = [y for y in annual_rates if y <= p.year]
        month_end = p.to_timestamp(how="end").normalize()
        if not known:
            idx, vals = [month_end], [base]
            continue
        frac = 1.0 if end >= month_end else end.day / p.days_in_month
        v *= (1.0 + annual_rates[max(known)]) ** (frac / 12.0)
        idx.append(min(month_end, end))
        vals.append(v)
    return pd.Series(vals, index=pd.DatetimeIndex(idx), dtype=float)


def growth_of(s: pd.Series, base: float = 100.0, start=None) -> pd.Series:
    """Quy chuỗi về ``base`` tại quan sát đầu tiên kể từ ``start``."""
    s = clean(s)
    if start is not None:
        s = s[s.index >= pd.Timestamp(start)]
    return s / float(s.iloc[0]) * base if len(s) else s


def summary(s: pd.Series, rf_annual: float = 0.0, bench: pd.Series | None = None) -> dict:
    """Bộ chỉ số chuẩn cho một chuỗi giá/NAV — dùng chung cho cổ phiếu, quỹ, kênh đầu tư."""
    s = clean(s)
    if len(s) < 2:
        return {"n": int(len(s))}
    ppy = periods_per_year(s)
    pr = period_returns(s)
    out = {
        "n": int(len(s)), "ppy": ppy,
        "first": s.index[0].date().isoformat(), "last": s.index[-1].date().isoformat(),
        "price": float(s.iloc[-1]),
        "ret": pr,
        "cagr": {k: annualize(pr[k], y) for k, y in PERIOD_YEARS.items()},
        "cagr_all": cagr(s),
        "vol_1y": ann_vol(s, ppy, window=ppy),
        "vol_3y": ann_vol(s, ppy, window=3 * ppy) if len(s) > 2.5 * ppy else None,
        "mdd": max_drawdown(s),
        "sharpe_3y": None, "sortino_3y": None,
    }
    tail = s[s.index >= s.index[-1] - pd.DateOffset(years=3)]
    if len(s) > 2.5 * ppy and len(tail) > 2.5 * ppy:
        out["sharpe_3y"] = sharpe(tail, rf_annual, ppy)
        out["sortino_3y"] = sortino(tail, rf_annual, ppy)
    if bench is not None:
        out["beta_1y"] = beta_corr(s.iloc[-ppy:], bench)
    return out
