"""Bảng chỉ số cho quỹ, cổ phiếu và các kênh đầu tư — ghép từ các hàm thuần trong ``core``.

Mọi con số ở đây là thống kê mô tả trên dữ liệu quá khứ, không phải nhận định hay khuyến nghị.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import core as c

OZ_PER_LUONG = 37.5 / 31.1034768   # 1 lượng = 37,5 g; 1 troy ounce = 31,1035 g


def _r(x, nd: int = 6):
    """Làm tròn để JSON gọn; NaN/inf → None."""
    if x is None:
        return None
    if isinstance(x, (float, np.floating)):
        return None if not math.isfinite(float(x)) else round(float(x), nd)
    return x


def _round_tree(o, nd: int = 6):
    if isinstance(o, dict):
        return {k: _round_tree(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round_tree(v, nd) for v in o]
    return _r(o, nd)


def percentile_ranks(values: dict[str, float | None], higher_is_better: bool = True) -> dict[str, float | None]:
    """Vị trí phần trăm (0–100) của từng mã trong nhóm; thiếu số liệu → None. Giá trị bằng nhau nhận hạng trung bình."""
    have = {k: v for k, v in values.items() if v is not None and math.isfinite(v)}
    out: dict[str, float | None] = {k: None for k in values}
    if len(have) < 5:
        return out
    ranks = pd.Series(have).rank(method="average", ascending=higher_is_better)
    n = len(have)
    for k, rk in ranks.items():
        out[k] = round(float((rk - 1) / (n - 1) * 100), 1)
    return out


# ------------------------------------------------------------------ quỹ mở
def fund_rows(funds: pd.DataFrame, navs: dict[int, pd.Series], rf: float, today) -> list[dict]:
    """Một dòng mỗi quỹ: lợi nhuận các kỳ, biến động, sụt giảm, Sharpe, phân phối lợi nhuận 1 năm."""
    today = pd.Timestamp(today)
    rows = []
    for rec in funds.to_dict("records"):
        s = c.clean(navs.get(int(rec["id"]), pd.Series(dtype=float)))
        if len(s) < 2:
            continue
        sm = c.summary(s, rf_annual=rf)
        row = {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in rec.items()}
        row.update({
            "nav": sm["price"], "nav_date": sm["last"], "first_nav": sm["first"],
            "age_years": round((s.index[-1] - s.index[0]).days / 365.25, 1),
            "stale": bool((today - s.index[-1]).days > 10),
            "ret": sm["ret"], "cagr": sm["cagr"], "cagr_all": sm["cagr_all"],
            "vol_1y": sm["vol_1y"], "vol_3y": sm["vol_3y"],
            "mdd": sm["mdd"]["mdd"] if sm["mdd"] else None,
            "mdd_peak": sm["mdd"]["peak"] if sm["mdd"] else None,
            "mdd_trough": sm["mdd"]["trough"] if sm["mdd"] else None,
            "dd_now": sm["mdd"]["current"] if sm["mdd"] else None,
            "sharpe_3y": sm["sharpe_3y"], "sortino_3y": sm["sortino_3y"],
            "roll_1y": c.rolling_stats(s, 1.0),
            "years": c.calendar_year_returns(s)[-8:],
        })
        rows.append(_round_tree(row))
    return rows


def category_index(navs: list[pd.Series], min_funds: int = 3, base: float = 100.0) -> pd.Series:
    """Chỉ số bình quân đều của một nhóm quỹ, tính từ lợi nhuận tháng của các quỹ có số liệu tháng đó.

    Lưu ý: chỉ gồm các quỹ đang hoạt động (thiên lệch sống sót), nên thường đẹp hơn thực tế của cả nhóm.
    """
    monthly = [c.month_end(s) for s in navs if len(s) > 30]
    if len(monthly) < min_funds:
        return pd.Series(dtype=float)
    def month_returns(m: pd.Series) -> pd.Series:
        g = m.groupby(m.index.to_period("M")).last()
        g = g.reindex(pd.period_range(g.index[0], g.index[-1], freq="M"))     # tháng thiếu → không bịa lợi nhuận gộp
        return g.pct_change(fill_method=None)

    # sort_index là bắt buộc: concat(axis=1) không tự sắp khi các quỹ bắt đầu ở những tháng khác nhau.
    rets = pd.concat([month_returns(m) for m in monthly], axis=1, sort=True).sort_index()
    ok = rets.count(axis=1) >= min_funds
    avg = rets[ok].mean(axis=1, skipna=True)
    if avg.empty:
        return pd.Series(dtype=float)
    idx = (1.0 + avg).cumprod() * base
    stamps = idx.index.to_timestamp(how="end").normalize()
    last_obs = max(m.index[-1] for m in monthly)
    idx.index = pd.DatetimeIndex([min(d, last_obs) for d in stamps])
    start = pd.Series([base], index=[stamps[0] - pd.offsets.MonthEnd(1)])
    return pd.concat([start, idx])


# ------------------------------------------------------------------ cổ phiếu
def stock_rows(listing: pd.DataFrame, prices: dict[str, pd.DataFrame], ratios: dict[str, dict],
               bench: pd.Series | None, rf: float) -> list[dict]:
    """Một dòng mỗi mã: giá, lợi nhuận, rủi ro, thanh khoản, chỉ số cơ bản và vị trí phần trăm theo nhóm tiêu chí."""
    info = {r["symbol"]: r for r in listing.to_dict("records")} if len(listing) else {}
    rows: dict[str, dict] = {}
    for sym, df in prices.items():
        if df is None or len(df) < 30:
            continue
        s = c.clean(pd.Series(df["close"].to_numpy(), index=pd.DatetimeIndex(df["date"])))
        if len(s) < 30:
            continue
        sm = c.summary(s, rf_annual=rf, bench=bench)
        vol = pd.Series(df["volume"].to_numpy(), index=pd.DatetimeIndex(df["date"])).reindex(s.index)
        adv = float((s * vol).iloc[-20:].mean()) / 1e9 if vol.notna().sum() >= 20 else None
        ma50, ma200 = c.sma(s, 50).iloc[-1], c.sma(s, 200).iloc[-1]
        year = s.iloc[-252:]
        mom = None
        if len(s) > 260:
            mom = float(s.iloc[-22] / s.iloc[-253] - 1.0)   # 12 tháng, bỏ tháng gần nhất
        fa = ratios.get(sym, {})
        price = float(s.iloc[-1])
        mcap = fa.get("market_cap")
        if mcap is None and fa.get("shares"):
            mcap = price * float(fa["shares"])
        meta = info.get(sym, {})
        rows[sym] = {
            "symbol": sym, "name": meta.get("name", ""), "exchange": meta.get("exchange", ""),
            "sector": meta.get("sector", "") or "Khác",
            "price": price, "date": sm["last"],
            "chg_1d": float(s.iloc[-1] / s.iloc[-2] - 1.0),
            "ret": sm["ret"], "cagr": sm["cagr"],
            "vol_1y": sm["vol_1y"], "mdd": sm["mdd"]["mdd"] if sm["mdd"] else None,
            "dd_now": sm["mdd"]["current"] if sm["mdd"] else None,
            "beta_1y": (sm.get("beta_1y") or {}).get("beta"),
            "rsi14": float(c.rsi(s).iloc[-1]) if len(s) > 15 else None,
            "ma50": None if pd.isna(ma50) else float(ma50), "ma200": None if pd.isna(ma200) else float(ma200),
            "hi_52w": float(year.max()), "lo_52w": float(year.min()), "pos_52w": c.range_position(s),
            "adv_20": adv, "mcap": None if mcap is None else float(mcap) / 1e9,
            "pe": fa.get("pe"), "pb": fa.get("pb"), "roe": fa.get("roe"), "roa": fa.get("roa"),
            "div_yield": fa.get("dividend_yield"), "de": fa.get("debt_to_equity"),
            "fa_period": fa.get("period"), "mom_12_1": mom,
        }
    syms = list(rows)
    pick = lambda key: {k: rows[k].get(key) for k in syms}                       # noqa: E731
    inv = lambda key: {k: (1.0 / v if v and v > 0 else None) for k, v in pick(key).items()}  # noqa: E731
    parts = {
        "value": [percentile_ranks(inv("pe")), percentile_ranks(inv("pb")), percentile_ranks(pick("div_yield"))],
        "quality": [percentile_ranks(pick("roe")), percentile_ranks(pick("roa"))],
        "momentum": [percentile_ranks(pick("mom_12_1"))],
        "stability": [percentile_ranks(pick("vol_1y"), higher_is_better=False)],
    }
    for sym in syms:
        pct = {}
        for name, comps in parts.items():
            vals = [p[sym] for p in comps if p[sym] is not None]
            pct[name] = round(sum(vals) / len(vals), 1) if vals else None
        rows[sym]["pct"] = pct
    return [_round_tree(rows[k]) for k in sorted(rows)]


def breadth(rows: list[dict]) -> dict:
    """Độ rộng thị trường trong nhóm theo dõi: số mã tăng/giảm, trên MA50/MA200."""
    n = len(rows)
    if not n:
        return {"n": 0}
    up = sum(1 for r in rows if (r.get("chg_1d") or 0) > 0)
    down = sum(1 for r in rows if (r.get("chg_1d") or 0) < 0)
    a50 = sum(1 for r in rows if r.get("ma50") and r["price"] > r["ma50"])
    a200 = sum(1 for r in rows if r.get("ma200") and r["price"] > r["ma200"])
    n200 = sum(1 for r in rows if r.get("ma200"))
    return {"n": n, "up": up, "down": down, "flat": n - up - down,
            "above_ma50": a50, "above_ma200": a200, "n_ma200": n200}


# ------------------------------------------------------------------ kênh đầu tư
def gold_vnd_from_world(xau_usd: pd.Series, usd_vnd: pd.Series) -> pd.Series:
    """Giá vàng thế giới quy đổi (đồng/lượng) = USD/ounce × ounce mỗi lượng × tỷ giá. Chưa gồm chênh lệch nội địa."""
    df = pd.concat([c.clean(xau_usd), c.clean(usd_vnd)], axis=1, join="inner", sort=True).sort_index().dropna()
    return (df.iloc[:, 0] * OZ_PER_LUONG * df.iloc[:, 1]).rename("gold")


def channel_pack(series: dict[str, pd.Series], meta: dict[str, dict], cpi: dict[int, float],
                 start_year: int) -> dict:
    """Gói so sánh các kênh: mức cuối tháng, lợi nhuận từng năm, thống kê dài hạn và ma trận tương quan."""
    monthly = {}
    for key, s in series.items():
        m = c.month_end(s)
        m = m[m.index >= pd.Timestamp(start_year - 1, 12, 1)]
        if len(m) >= 13:
            monthly[key] = m.groupby(m.index.to_period("M")).last()
    if not monthly:
        return {"channels": [], "years": [], "yearly": {}, "months": [], "levels": {}, "corr": None, "cpi": {},
                "ytd_year": None}
    last_day = max(c.clean(series[k]).index[-1] for k in monthly)
    periods = sorted(set().union(*[set(m.index) for m in monthly.values()]))
    all_p = pd.period_range(periods[0], periods[-1], freq="M")
    levels = pd.DataFrame({k: m.reindex(all_p) for k, m in monthly.items()})
    years = list(range(max(start_year, all_p[0].year + (0 if all_p[0].month == 12 else 1)), all_p[-1].year + 1))
    yearly: dict[str, list] = {}
    channels = []
    for key in monthly:
        col = levels[key].dropna()
        raw = c.clean(series[key])
        stamps = list(col.index.to_timestamp(how="end").normalize())
        stamps[-1] = min(stamps[-1], raw.index[-1])              # tháng cuối chưa trọn: ghi đúng ngày quan sát cuối
        s = pd.Series(col.to_numpy(), index=pd.DatetimeIndex(stamps))
        by_year = {y["year"]: y for y in c.calendar_year_returns(s)}
        # Năm lẻ ở đầu chuỗi bị bỏ; năm hiện tại (chưa trọn) vẫn hiện và được đánh dấu ở ``ytd_year``.
        yearly[key] = [_r(by_year[y]["ret"]) if y in by_year and (not by_year[y]["partial"] or y == years[-1])
                       else None for y in years]
        full = [by_year[y]["ret"] for y in years if y in by_year and not by_year[y]["partial"]]
        # Kỳ 1/3/5/10 năm: chuỗi ngày/tuần dùng đúng quan sát gốc; chuỗi tháng nội suy mốc đầu kỳ theo lãi kép.
        pr = c.period_returns(raw) if c.periods_per_year(raw) >= 52 else c.period_returns(s, interpolate=True)
        mdd = c.max_drawdown(s)
        channels.append(_round_tree({
            "key": key, **meta.get(key, {"name": key}),
            "first": max(raw.index[0], pd.Timestamp(start_year - 1, 12, 1)).date().isoformat(),
            "last": raw.index[-1].date().isoformat(),
            "cagr_3y": c.annualize(pr["3Y"], 3), "cagr_5y": c.annualize(pr["5Y"], 5),
            "cagr_10y": c.annualize(pr["10Y"], 10), "cagr_all": c.cagr(s),
            "ret_1y": pr["1Y"], "ret_ytd": pr["YTD"],
            "vol": c.ann_vol(s, 12), "mdd": mdd["mdd"] if mdd else None,
            "mdd_peak": mdd["peak"] if mdd else None, "mdd_trough": mdd["trough"] if mdd else None,
            "best_year": max(full) if full else None, "worst_year": min(full) if full else None,
            "pos_years": sum(1 for v in full if v > 0), "n_years": len(full),
        }))
    rets = levels.pct_change(fill_method=None).iloc[-120:]
    keys = [k for k in monthly if rets[k].count() >= 24]
    corr = None
    if len(keys) >= 2:
        cm = rets[keys].corr(min_periods=24)
        corr = {"keys": keys, "matrix": [[_r(cm.loc[a, b], 3) for b in keys] for a in keys],
                "from": str(rets.index[0]), "to": str(rets.index[-1])}
    return {
        "channels": channels, "years": years, "yearly": yearly,
        "months": [str(p) for p in all_p],
        "levels": {k: [_r(v, 4) for v in levels[k].where(levels[k].notna(), None).tolist()] for k in monthly},
        "corr": corr,
        "cpi": {str(y): _r(v / 100.0) for y, v in cpi.items() if y >= start_year},
        "ytd_year": years[-1] if last_day < pd.Timestamp(last_day.year, 12, 28) else None,
        "last_day": last_day.date().isoformat(),
    }
