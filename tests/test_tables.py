"""Bảng chỉ số: thứ hạng phần trăm, chỉ số bình quân nhóm quỹ, bảng quỹ/cổ phiếu, gói so sánh kênh."""
import numpy as np
import pandas as pd
import pytest

from dautu.analytics import core as c
from dautu.analytics import tables as t


def monthly_nav(start: str, months: int, monthly_ret: float, base: float = 10_000.0) -> pd.Series:
    """NAV mỗi ngày lịch; giá trị cuối mỗi tháng tăng đúng ``monthly_ret`` so với cuối tháng trước."""
    first = pd.Timestamp(start)
    days = pd.date_range(first, first + pd.offsets.MonthEnd(months), freq="D")
    month_no = (days.year - first.year) * 12 + (days.month - first.month)
    frac = days.day / days.days_in_month
    return pd.Series(base * (1 + monthly_ret) ** (month_no + frac), index=days)


# ---------------------------------------------------------------- thứ hạng phần trăm
def test_percentile_ranks_order_ties_and_missing():
    r = t.percentile_ranks({"a": 1.0, "b": 2.0, "c": 2.0, "d": 4.0, "e": 5.0, "f": None, "g": float("nan")})
    assert r == {"a": 0.0, "b": 37.5, "c": 37.5, "d": 75.0, "e": 100.0, "f": None, "g": None}
    low = t.percentile_ranks({"a": 1.0, "b": 2.0, "c": 3.0, "d": 4.0, "e": 5.0}, higher_is_better=False)
    assert low["a"] == 100.0 and low["e"] == 0.0


def test_percentile_ranks_needs_five_values():
    assert t.percentile_ranks({"a": 1.0, "b": 2.0, "c": 3.0, "d": 4.0}) == {"a": None, "b": None, "c": None, "d": None}


def test_round_tree_turns_non_finite_into_none():
    assert t._round_tree({"a": float("nan"), "b": [float("inf"), 1.23456789], "c": "x", "d": None, "e": np.float64(2.5)}) == \
        {"a": None, "b": [None, 1.234568], "c": "x", "d": None, "e": 2.5}


# ---------------------------------------------------------------- chỉ số bình quân nhóm quỹ
def test_category_index_is_chronological_when_funds_start_at_different_times():
    """Hồi quy: quỹ đứng đầu danh sách ra đời muộn nhất từng làm các tháng trước đó bị xếp xuống cuối chuỗi."""
    late = monthly_nav("2021-06-01", 18, 0.02)
    a, b, d = monthly_nav("2020-01-01", 35, 0.01), monthly_nav("2020-01-01", 35, 0.01), monthly_nav("2020-01-01", 35, 0.01)
    idx = t.category_index([late, a, b, d])
    assert idx.index.is_monotonic_increasing and not idx.index.has_duplicates
    r = idx.pct_change().dropna()
    assert r.loc[:"2021-06-30"].round(6).eq(0.01).all()                  # trước khi quỹ mới có đủ một tháng: chỉ 3 quỹ 1%
    assert r.loc["2021-07-31":].round(6).eq(0.0125).all()                # sau đó: (1% × 3 + 2%) / 4
    assert idx.iloc[0] == 100.0 and idx.index[0] == pd.Timestamp("2020-01-31")


def test_category_index_needs_three_funds_each_month():
    a, b = monthly_nav("2020-01-01", 24, 0.01), monthly_nav("2020-01-01", 24, 0.01)
    assert t.category_index([a, b]).empty
    third = monthly_nav("2021-01-01", 12, 0.03)
    idx = t.category_index([a, b, third])
    assert idx.index[0] == pd.Timestamp("2021-01-31")                    # tháng 2/2021 là tháng đầu có đủ 3 lợi nhuận
    assert idx.pct_change().dropna().round(6).eq(round((0.01 + 0.01 + 0.03) / 3, 6)).all()


def test_category_index_does_not_invent_return_across_missing_month():
    full = [monthly_nav("2020-01-01", 12, 0.01) for _ in range(3)]
    gap = monthly_nav("2020-01-01", 12, 0.05)
    gap = gap[(gap.index < "2020-06-01") | (gap.index >= "2020-07-01")]   # mất trọn tháng 6
    r = t.category_index([*full, gap]).pct_change().dropna()
    assert r.loc["2020-05-31"] == pytest.approx(0.02)                    # (1% × 3 + 5%) / 4
    assert r.loc["2020-06-30"] == pytest.approx(0.01)                    # quỹ thiếu số liệu bị loại khỏi tháng 6…
    assert r.loc["2020-07-31"] == pytest.approx(0.01)                    # …và tháng 7 (không có mốc cuối tháng 6)
    assert r.loc["2020-08-31"] == pytest.approx(0.02)


def test_category_index_last_stamp_is_last_observation():
    navs = [monthly_nav("2020-01-01", 12, 0.01) for _ in range(3)]
    cut = [s[s.index <= "2020-12-10"] for s in navs]
    idx = t.category_index(cut)
    assert idx.index[-1] == pd.Timestamp("2020-12-10")                   # tháng chưa trọn: ghi ngày quan sát cuối


# ---------------------------------------------------------------- bảng quỹ
def test_fund_rows_fields_and_skips(demo_ds):
    funds = demo_ds.funds.copy()
    navs = dict(demo_ds.navs)
    one_point = int(funds["id"].iloc[0])
    stale = int(funds["id"].iloc[1])
    navs[one_point] = navs[one_point].iloc[:1]
    navs[stale] = navs[stale][navs[stale].index <= "2026-11-20"]
    rows = {r["id"]: r for r in t.fund_rows(funds, navs, 0.05, "2026-12-10")}
    assert one_point not in rows and len(rows) == len(funds) - 1
    assert rows[stale]["stale"] is True and rows[stale]["nav_date"] == "2026-11-20"
    r = rows[int(funds["id"].iloc[2])]
    assert r["stale"] is False and r["nav_date"] == "2026-12-10"
    assert set(r["ret"]) == {"1W", "1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "YTD"}
    assert -1 <= r["mdd"] <= 0 and r["age_years"] > 0
    assert all(y["year"] <= 2026 for y in r["years"]) and r["years"][-1]["partial"] is True


def test_fund_rows_values_match_core(demo_ds):
    rec = demo_ds.funds.iloc[3]
    s = c.clean(demo_ds.navs[int(rec["id"])])
    row = [r for r in t.fund_rows(demo_ds.funds, demo_ds.navs, 0.05, "2026-12-10") if r["id"] == int(rec["id"])][0]
    assert row["nav"] == pytest.approx(float(s.iloc[-1]), abs=1e-6)
    assert row["ret"]["1Y"] == pytest.approx(c.period_returns(s)["1Y"], abs=1e-6)
    assert row["mdd"] == pytest.approx(c.max_drawdown(s)["mdd"], abs=1e-6)


# ---------------------------------------------------------------- bảng cổ phiếu
def flat_prices(n: int, price: float, volume: float, last: float | None = None) -> pd.DataFrame:
    days = pd.bdate_range(end="2026-12-10", periods=n)
    close = np.full(n, price)
    if last is not None:
        close[-1] = last
    return pd.DataFrame({"date": days, "open": close, "high": close, "low": close, "close": close, "volume": volume})


def test_stock_rows_hand_checked_values():
    listing = pd.DataFrame([{"symbol": "AAA", "name": "Công ty A", "exchange": "HOSE", "sector": "Bán lẻ"}])
    prices = {"AAA": flat_prices(300, 20_000, 1_000_000, last=21_000), "BBB": flat_prices(100, 50_000, 0), "CCC": flat_prices(10, 9_000, 5)}
    ratios = {"AAA": {"pe": 10.0, "pb": 2.0, "roe": 0.2, "shares": 500_000_000}, "BBB": {"market_cap": 3e12}}
    rows = {r["symbol"]: r for r in t.stock_rows(listing, prices, ratios, None, 0.05)}
    assert set(rows) == {"AAA", "BBB"}                                   # dưới 30 phiên bị bỏ
    a = rows["AAA"]
    assert a["price"] == 21_000 and a["chg_1d"] == pytest.approx(0.05) and a["date"] == "2026-12-10"
    assert a["mcap"] == pytest.approx(21_000 * 500_000_000 / 1e9)        # tỷ đồng, suy từ số cổ phiếu
    assert a["adv_20"] == pytest.approx((19 * 20_000 + 21_000) * 1_000_000 / 20 / 1e9)
    assert a["hi_52w"] == 21_000 and a["lo_52w"] == 20_000 and a["pos_52w"] == 1.0
    assert a["ma50"] == pytest.approx(20_020.0) and a["ma200"] == pytest.approx(20_005.0)
    assert a["mom_12_1"] == pytest.approx(0.0) and a["sector"] == "Bán lẻ"
    b = rows["BBB"]
    assert b["mcap"] == pytest.approx(3000.0) and b["sector"] == "Khác" and b["name"] == ""
    assert b["mom_12_1"] is None and b["ma200"] is None and b["pe"] is None
    assert a["pct"] == {"value": None, "quality": None, "momentum": None, "stability": None}   # nhóm < 5 mã: không xếp hạng


def test_stock_rows_percentiles_on_demo(demo_ds):
    bench = c.clean(pd.Series(demo_ds.indices["VNINDEX"]["close"].to_numpy(), index=pd.DatetimeIndex(demo_ds.indices["VNINDEX"]["date"])))
    rows = t.stock_rows(demo_ds.listing, demo_ds.prices, demo_ds.ratios, bench, 0.05)
    assert len(rows) == 40 and [r["symbol"] for r in rows] == sorted(r["symbol"] for r in rows)
    for r in rows:
        for v in r["pct"].values():
            assert v is None or 0 <= v <= 100
        assert r["lo_52w"] <= r["price"] <= r["hi_52w"] and 0 <= r["pos_52w"] <= 1
        assert r["beta_1y"] is None or -1 < r["beta_1y"] < 4
    vols = sorted(rows, key=lambda r: r["vol_1y"])
    assert vols[0]["pct"]["stability"] == 100.0 and vols[-1]["pct"]["stability"] == 0.0     # ít dao động nhất → hạng cao nhất
    cheapest = min((r for r in rows if r["pe"] and r["pe"] > 0), key=lambda r: r["pe"])
    assert cheapest["pct"]["value"] > 50


def test_breadth_counts():
    rows = [{"chg_1d": 0.01, "price": 10, "ma50": 9, "ma200": 12}, {"chg_1d": -0.02, "price": 10, "ma50": 11, "ma200": 8},
            {"chg_1d": 0.0, "price": 10, "ma50": None, "ma200": None}, {"chg_1d": None, "price": 10, "ma50": 9.5, "ma200": 9}]
    assert t.breadth(rows) == {"n": 4, "up": 1, "down": 1, "flat": 2, "above_ma50": 2, "above_ma200": 2, "n_ma200": 3}
    assert t.breadth([]) == {"n": 0}


# ---------------------------------------------------------------- vàng quy đổi
def test_gold_world_to_vnd_per_luong():
    days = pd.to_datetime(["2026-12-08", "2026-12-09", "2026-12-10"])
    xau = pd.Series([2000.0, 2100.0, 2200.0], index=days)
    usd = pd.Series([25_000.0, 25_100.0], index=days[[0, 2]])
    g = t.gold_vnd_from_world(xau, usd)
    assert list(g.index) == [days[0], days[2]]                           # chỉ lấy ngày có cả hai
    assert g.iloc[0] == pytest.approx(2000 * 25_000 * 37.5 / 31.1034768)  # ≈ 60,28 triệu đồng/lượng
    assert g.iloc[0] == pytest.approx(60_282_650.6, rel=1e-6)


# ---------------------------------------------------------------- gói so sánh kênh
def growth(start: str, end: str, annual: float, base: float = 100.0) -> pd.Series:
    days = pd.date_range(start, end, freq="D")
    return pd.Series(base * (1 + annual) ** (np.arange(len(days)) / 365.25), index=days)


@pytest.fixture(scope="module")
def pack():
    series = {
        "a": growth("2019-06-15", "2026-12-10", 0.10),
        "b": growth("2019-12-31", "2026-12-10", 0.05),
        "short": growth("2026-03-01", "2026-12-10", 0.50),             # dưới 13 tháng → bị bỏ
    }
    meta = {"a": {"name": "Kênh A", "slot": 1}, "b": {"name": "Kênh B", "slot": 2}}
    return t.channel_pack(series, meta, {2019: 2.8, 2020: 3.2, 2024: 3.6}, start_year=2020)


def test_channel_pack_shape(pack):
    assert [ch["key"] for ch in pack["channels"]] == ["a", "b"]
    assert pack["years"] == [2020, 2021, 2022, 2023, 2024, 2025, 2026]
    assert pack["months"][0] == "2019-12" and pack["months"][-1] == "2026-12" and len(pack["months"]) == 85
    assert all(len(v) == len(pack["months"]) for v in pack["levels"].values())
    assert all(len(v) == len(pack["years"]) for v in pack["yearly"].values())
    assert pack["last_day"] == "2026-12-10" and pack["ytd_year"] == 2026
    assert pack["cpi"] == {"2020": 0.032, "2024": 0.036}                 # phần trăm → tỷ lệ; bỏ năm trước mốc bắt đầu


def test_channel_pack_yearly_returns(pack):
    a = pack["yearly"]["a"]
    assert a[0] == pytest.approx(1.10 ** (366 / 365.25) - 1, abs=1e-5)   # 2020 là năm nhuận
    assert a[3] == pytest.approx(1.10 ** (365 / 365.25) - 1, abs=1e-5)
    assert a[-1] == pytest.approx(1.10 ** (344 / 365.25) - 1, abs=1e-5)  # 2026: từ 31/12/2025 đến 10/12/2026
    ch = pack["channels"][0]
    assert ch["first"] == "2019-12-01" and ch["last"] == "2026-12-10"    # dữ liệu trước mốc bắt đầu không được tính
    assert ch["n_years"] == 6 and ch["pos_years"] == 6                   # năm chưa trọn không vào thống kê năm tốt/xấu
    assert ch["best_year"] == pytest.approx(a[0], abs=1e-6)
    assert ch["cagr_5y"] == pytest.approx(0.10, abs=2e-4) and ch["ret_1y"] == pytest.approx(0.10, abs=2e-4)
    assert ch["mdd"] == 0 and ch["name"] == "Kênh A" and ch["slot"] == 1


def test_channel_pack_correlation(pack):
    corr = pack["corr"]
    assert corr["keys"] == ["a", "b"]
    m = corr["matrix"]
    assert m[0][0] == 1.0 and m[1][1] == 1.0 and m[0][1] == m[1][0] and -1 <= m[0][1] <= 1


def test_channel_pack_full_year_has_no_ytd_marker():
    series = {"a": growth("2019-12-31", "2025-12-31", 0.08)}
    p = t.channel_pack(series, {}, {}, 2020)
    assert p["ytd_year"] is None and p["last_day"] == "2025-12-31" and p["years"][-1] == 2025
    assert p["yearly"]["a"][-1] == pytest.approx(1.08 ** (365 / 365.25) - 1, abs=1e-5)
    assert p["corr"] is None and p["channels"][0]["name"] == "a"


def test_channel_pack_hides_partial_first_year():
    series = {"late": growth("2022-05-10", "2026-12-10", 0.07), "full": growth("2019-12-31", "2026-12-10", 0.07)}
    p = t.channel_pack(series, {}, {}, 2020)
    late = dict(zip(p["years"], p["yearly"]["late"]))
    assert late[2020] is None and late[2021] is None and late[2022] is None     # năm đầu chỉ có 8 tháng: để trống
    assert late[2023] == pytest.approx(1.07 ** (365 / 365.25) - 1, abs=1e-5)
    lv = dict(zip(p["months"], p["levels"]["late"]))
    assert lv["2022-04"] is None and lv["2022-05"] is not None


def test_channel_pack_monthly_series_period_is_exact_length():
    """Chuỗi tháng (tiền gửi): kỳ 1 năm/5 năm phải đúng độ dài, không dôi thêm phần tháng lẻ."""
    dep = c.compound_index({y: 0.06 for y in range(2019, 2027)}, "2020-01-01", "2026-12-10")
    ch = t.channel_pack({"deposit": dep}, {}, {}, 2020)["channels"][0]
    assert ch["ret_1y"] == pytest.approx(0.06, abs=3e-4)                 # không nội suy sẽ ra ≈ 6,2% (12 tháng + 10 ngày)
    assert ch["cagr_5y"] == pytest.approx(0.06, abs=3e-4) and ch["cagr_3y"] == pytest.approx(0.06, abs=3e-4)
    assert ch["cagr_all"] == pytest.approx(0.06, abs=3e-4) and ch["last"] == "2026-12-10"


def test_channel_pack_empty():
    p = t.channel_pack({"x": growth("2026-06-01", "2026-12-10", 0.1)}, {}, {}, 2020)
    assert p["channels"] == [] and p["months"] == [] and p["corr"] is None
