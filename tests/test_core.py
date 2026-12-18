"""Kiểm thử các hàm phân tích bằng ví dụ tính tay và số liệu đã công bố."""
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from dautu.analytics import core as c


def daily(start, end, rate=0.001, base=100.0):
    """Chuỗi mỗi ngày lịch, tăng đúng ``rate``/ngày → mọi lợi nhuận tính tay được."""
    idx = pd.date_range(start, end, freq="D")
    return pd.Series(base * (1 + rate) ** np.arange(len(idx)), index=idx)


# ---------------------------------------------------------------- chuẩn hoá
def test_clean_drops_bad_values_duplicates_and_sorts():
    s = pd.Series([5.0, np.nan, -1.0, 0.0, 7.0, 9.0],
                  index=pd.to_datetime(["2024-01-03", "2024-01-01", "2024-01-02", "2024-01-04", "2024-01-03", "2024-01-05"]))
    out = c.clean(s)
    assert list(out.index.strftime("%Y-%m-%d")) == ["2024-01-03", "2024-01-05"]
    assert list(out) == [7.0, 9.0]  # ngày trùng giữ bản cuối


def test_clean_strips_timezone_and_time():
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2024-01-01T15:00:00+07:00", "2024-01-02T09:30:00+07:00"]))
    out = c.clean(s)
    assert out.index.tz is None and all(t.hour == 0 for t in out.index)


@pytest.mark.parametrize("freq,expected", [("B", 252), ("W-FRI", 52), ("ME", 12), ("QE", 4), ("YE", 1)])
def test_periods_per_year(freq, expected):
    idx = pd.date_range("2020-01-01", periods=12, freq=freq)
    assert c.periods_per_year(pd.Series(range(1, 13), index=idx, dtype=float)) == expected


def test_asof_picks_last_observation_not_after_date():
    s = pd.Series([1.0, 2.0, 3.0], index=pd.to_datetime(["2024-01-05", "2024-01-08", "2024-01-09"]))
    assert c.asof(s, "2024-01-07") == (pd.Timestamp("2024-01-05"), 1.0)   # cuối tuần → lùi về thứ Sáu
    assert c.asof(s, "2024-01-08")[1] == 2.0
    assert c.asof(s, "2024-01-04") is None                               # trước quan sát đầu
    assert c.asof(s, "2024-03-01", max_gap_days=10) is None               # quá xa


# ---------------------------------------------------------------- lợi nhuận
def test_period_returns_match_hand_calculation():
    s = daily("2019-01-01", "2026-12-10")
    r = c.period_returns(s)
    assert r["1W"] == pytest.approx(1.001 ** 7 - 1)
    assert r["1M"] == pytest.approx(1.001 ** 30 - 1)         # 10/11 → 10/12
    assert r["1Y"] == pytest.approx(1.001 ** 365 - 1)
    assert r["5Y"] == pytest.approx(1.001 ** (365 * 5 + 1) - 1)   # có 1 ngày nhuận (2024)
    assert r["YTD"] == pytest.approx(1.001 ** 344 - 1)       # 31/12/2025 → 10/12/2026
    assert r["10Y"] is None                                  # chưa đủ lịch sử


def test_period_returns_refuses_stale_anchor():
    idx = pd.to_datetime(["2025-01-02", "2025-01-03", "2026-12-09", "2026-12-10"])
    r = c.period_returns(pd.Series([100.0, 101, 150, 151], index=idx))
    assert r["1M"] is None and r["1Y"] is None   # không có quan sát gần mốc → không bịa số
    assert r["1W"] is None


def test_period_returns_short_series():
    assert set(c.period_returns(pd.Series([1.0], index=pd.to_datetime(["2024-01-01"]))).values()) == {None}


def test_cagr_and_annualize():
    s = pd.Series([100.0, 200.0], index=pd.to_datetime(["2020-01-01", "2022-01-01"]))
    assert c.cagr(s) == pytest.approx(math.sqrt(2) - 1, abs=1e-3)
    assert c.cagr(s.iloc[:1]) is None
    assert c.cagr(pd.Series([100.0, 110.0], index=pd.to_datetime(["2024-01-01", "2024-06-01"]))) is None
    assert c.annualize(0.21, 2) == pytest.approx(0.1)
    assert c.annualize(None, 3) is None and c.annualize(-1.0, 3) is None


def test_calendar_year_returns():
    idx = pd.to_datetime(["2020-01-02", "2020-12-31", "2021-12-31", "2022-12-30", "2023-06-30"])
    out = c.calendar_year_returns(pd.Series([80.0, 100, 120, 90, 99], index=idx))
    got = {o["year"]: (round(o["ret"], 6), o["partial"]) for o in out}
    assert got == {2020: (0.25, True), 2021: (0.2, False), 2022: (-0.25, False), 2023: (0.1, True)}


def test_rolling_stats_on_steady_growth():
    st = c.rolling_stats(daily("2020-01-01", "2023-12-31"), years=1)
    assert st["pct_positive"] == 1.0
    assert st["min"] == pytest.approx(1.001 ** 365 - 1, rel=1e-3)
    assert st["max"] == pytest.approx(1.001 ** 366 - 1, rel=1e-3)
    assert st["n"] > 1000


# ---------------------------------------------------------------- rủi ro
def test_max_drawdown():
    idx = pd.date_range("2024-01-01", periods=5, freq="D")
    m = c.max_drawdown(pd.Series([100.0, 120, 90, 95, 130], index=idx))
    assert m["mdd"] == pytest.approx(-0.25)
    assert (m["peak"], m["trough"], m["recovered"]) == ("2024-01-02", "2024-01-03", "2024-01-05")
    assert m["current"] == 0.0 and m["days_to_trough"] == 1


def test_max_drawdown_not_recovered():
    idx = pd.date_range("2024-01-01", periods=4, freq="D")
    m = c.max_drawdown(pd.Series([100.0, 50, 60, 70], index=idx))
    assert m["mdd"] == pytest.approx(-0.5) and m["recovered"] is None and m["current"] == pytest.approx(-0.3)


def test_ann_vol_matches_definition_and_is_zero_for_constant_growth():
    assert c.ann_vol(daily("2024-01-01", "2024-12-31"), ppy=252) == pytest.approx(0.0, abs=1e-12)
    rng = np.random.default_rng(7)
    lr = rng.normal(0, 0.01, 500)
    s = pd.Series(100 * np.exp(np.cumsum(lr)), index=pd.bdate_range("2023-01-02", periods=500))
    expected = np.std(np.diff(np.log(s.to_numpy())), ddof=1) * math.sqrt(252)
    assert c.ann_vol(s) == pytest.approx(expected)
    assert 0.13 < c.ann_vol(s) < 0.19          # ~1%/ngày ≈ 15,9%/năm
    assert c.ann_vol(s.iloc[:10]) is None       # quá ít quan sát


def test_sharpe_and_sortino():
    rets = np.array([0.02, -0.01] * 30)
    s = pd.Series(100 * np.cumprod(1 + rets), index=pd.bdate_range("2024-01-01", periods=60))
    r = s.pct_change().dropna().to_numpy()
    rf_p = 1.05 ** (1 / 252) - 1
    assert c.sharpe(s, 0.05) == pytest.approx((r.mean() - rf_p) / r.std(ddof=1) * math.sqrt(252))
    assert c.sharpe(s, 0.0) > c.sharpe(s, 0.05)
    assert c.sortino(s, 0.0) > c.sharpe(s, 0.0) > 0   # biến động chiều giảm nhỏ hơn tổng biến động
    assert c.sharpe(daily("2024-01-01", "2024-06-01")) is None   # độ lệch chuẩn ≈ 0 → không xác định


def test_beta_and_correlation():
    rng = np.random.default_rng(3)
    rb = rng.normal(0.0005, 0.01, 300)
    idx = pd.bdate_range("2024-01-01", periods=301)
    bench = pd.Series(1000 * np.cumprod(np.r_[1, 1 + rb]), index=idx)
    stock = pd.Series(50 * np.cumprod(np.r_[1, 1 + 2 * rb]), index=idx)
    out = c.beta_corr(stock, bench)
    assert out["beta"] == pytest.approx(2.0) and out["corr"] == pytest.approx(1.0)
    assert c.beta_corr(stock.iloc[:10], bench) is None


def test_month_end_keeps_last_observation_date():
    idx = pd.to_datetime(["2024-01-30", "2024-01-31", "2024-02-27", "2024-02-28", "2024-03-01"])
    m = c.month_end(pd.Series([1.0, 2, 3, 4, 5], index=idx))
    assert list(m.index.strftime("%Y-%m-%d")) == ["2024-01-31", "2024-02-28", "2024-03-01"]
    assert list(m) == [2.0, 4.0, 5.0]


# ---------------------------------------------------------------- chỉ báo
def test_rsi_matches_published_wilder_example():
    px = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28,
          46.28, 46.00, 46.03, 46.41, 46.22, 45.64]
    s = pd.Series(px, index=pd.bdate_range("2024-01-01", periods=len(px)))
    r = c.rsi(s, 14)
    assert r.iloc[:14].isna().all()
    assert r.iloc[14] == pytest.approx(70.46, abs=0.15)
    assert r.iloc[15] == pytest.approx(66.25, abs=0.15)
    assert r.iloc[19] == pytest.approx(57.92, abs=0.15)


def test_rsi_extremes_and_sma():
    up = pd.Series(np.arange(1.0, 31.0), index=pd.bdate_range("2024-01-01", periods=30))
    assert c.rsi(up).iloc[-1] == 100.0
    assert c.sma(up, 5).iloc[-1] == pytest.approx(28.0)
    assert c.sma(up, 5).iloc[:4].isna().all()
    assert c.range_position(up) == 1.0


# ---------------------------------------------------------------- dòng tiền
def test_xirr_microsoft_example():
    flows = [(date(2008, 1, 1), -10000), (date(2008, 3, 1), 2750), (date(2008, 10, 30), 4250),
             (date(2009, 2, 15), 3250), (date(2009, 4, 1), 2750)]
    assert c.xirr(flows) == pytest.approx(0.373362535, abs=1e-6)   # ví dụ trong tài liệu hàm XIRR của Excel


def test_xirr_simple_and_degenerate():
    assert c.xirr([(date(2021, 1, 1), -1000), (date(2022, 1, 1), 1100)]) == pytest.approx(0.10, abs=1e-9)
    assert c.xirr([(date(2021, 1, 1), -1000), (date(2022, 1, 1), 900)]) == pytest.approx(-0.10, abs=1e-9)
    assert c.xirr([(date(2021, 1, 1), -1000), (date(2022, 1, 1), -5)]) is None     # không có dòng thu
    assert c.xirr([(date(2021, 1, 1), -1000)]) is None


def test_dca_hand_example():
    idx = pd.to_datetime(["2024-01-02", "2024-02-01", "2024-02-20"])
    out = c.dca(pd.Series([10.0, 20.0, 20.0], index=idx), amount=100)
    assert out["n"] == 2 and out["invested"] == 200
    assert out["value"] == pytest.approx(300)            # 10 + 5 đơn vị × 20
    assert out["total_return"] == pytest.approx(0.5)
    assert out["avg_cost"] == pytest.approx(200 / 15)
    assert out["lump_value"] == pytest.approx(400)       # bỏ cả 200 từ đầu: 20 đơn vị × 20
    assert out["xirr"] > 1.0


def test_dca_flat_price_gives_zero_return_and_fee_reduces_units():
    s = pd.Series(10.0, index=pd.bdate_range("2023-01-02", "2024-12-31"))
    out = c.dca(s, 1_000_000)
    assert out["n"] == 24 and out["total_return"] == pytest.approx(0.0)
    assert out["xirr"] == pytest.approx(0.0, abs=1e-6)
    assert c.dca(s, 1_000_000, fee_rate=0.01)["total_return"] == pytest.approx(-0.01)
    assert c.dca(s.iloc[:1], 100) is None


def test_compound_index_and_growth_of():
    idx = c.compound_index({2024: 0.12}, "2024-01-01", "2024-12-31")
    assert len(idx) == 13 and idx.iloc[0] == 100.0 and idx.index[0] == pd.Timestamp("2023-12-31")
    assert idx.iloc[-1] == pytest.approx(112.0)
    two = c.compound_index({2023: 0.10, 2024: 0.05}, "2023-01-01", "2025-06-30")
    assert two.iloc[12] == pytest.approx(110.0) and two.iloc[24] == pytest.approx(115.5)
    assert two.iloc[-1] == pytest.approx(115.5 * 1.05 ** 0.5)     # 2025 dùng lãi suất năm gần nhất
    yrs = {y["year"]: round(y["ret"], 6) for y in c.calendar_year_returns(two) if not y["partial"]}
    assert yrs == {2023: 0.10, 2024: 0.05}
    part = c.compound_index({2024: 0.12}, "2024-01-01", "2024-02-15")
    assert part.index[-1] == pd.Timestamp("2024-02-15")
    assert part.iloc[-1] == pytest.approx(100 * 1.12 ** (1 / 12) * 1.12 ** (15 / 29 / 12))
    g = c.growth_of(pd.Series([50.0, 75.0], index=pd.to_datetime(["2024-01-01", "2024-06-01"])))
    assert list(g) == [100.0, 150.0]


def test_summary_shape():
    out = c.summary(daily("2020-01-01", "2026-12-10"), rf_annual=0.05)
    assert out["ret"]["1Y"] == pytest.approx(1.001 ** 365 - 1)
    assert out["cagr"]["3Y"] == pytest.approx(c.annualize(1.001 ** 1096 - 1, 3))
    assert out["mdd"]["mdd"] == 0.0 and out["price"] == pytest.approx(100 * 1.001 ** 2535)
    assert c.summary(pd.Series(dtype=float)) == {"n": 0}


# ---------------------------------------------------------------- giá trị tại một ngày, nội suy chuỗi tháng
def test_value_at_uses_previous_observation_by_default():
    s = pd.Series([100.0, 110.0], index=pd.to_datetime(["2024-01-31", "2024-02-29"]))
    assert c.value_at(s, "2024-02-15") == (pd.Timestamp("2024-01-31"), 100.0)
    assert c.value_at(s, "2024-01-30") is None
    assert c.value_at(s, "2024-03-15") == (pd.Timestamp("2024-02-29"), 110.0)


def test_value_at_interpolates_geometrically_between_observations():
    s = pd.Series([100.0, 121.0], index=pd.to_datetime(["2024-01-01", "2024-01-03"]))
    d, v = c.value_at(s, "2024-01-02", interpolate=True)
    assert d == pd.Timestamp("2024-01-02") and v == pytest.approx(110.0)        # trung bình nhân, không phải 110,5
    assert c.value_at(s, "2024-01-03", interpolate=True) == (pd.Timestamp("2024-01-03"), 121.0)
    assert c.value_at(s, "2024-02-01", interpolate=True) == (pd.Timestamp("2024-01-03"), 121.0)   # sau quan sát cuối: không ngoại suy


def test_period_returns_on_monthly_series_with_and_without_interpolation():
    idx = pd.date_range("2019-12-31", "2026-11-30", freq="ME").append(pd.DatetimeIndex(["2026-12-10"]))
    days = (idx - idx[0]).days.to_numpy()
    s = pd.Series(100.0 * 1.08 ** (days / 365.25), index=idx)                   # đúng 8%/năm theo ngày
    exact = c.period_returns(s, interpolate=True)
    assert exact["1Y"] == pytest.approx(1.08 ** (365 / 365.25) - 1, abs=1e-9)
    assert exact["5Y"] == pytest.approx(1.08 ** (1826 / 365.25) - 1, abs=1e-9)
    loose = c.period_returns(s)
    assert loose["1Y"] == pytest.approx(1.08 ** (375 / 365.25) - 1, abs=1e-9)    # mốc lùi về 30/11/2025: dôi 10 ngày
    assert loose["1Y"] > exact["1Y"]
