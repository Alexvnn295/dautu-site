"""Kiểm tra chất lượng dữ liệu đầu vào và cấu trúc gói JSON đầu ra."""
import copy

import numpy as np
import pandas as pd
import pytest

from dautu import demo, validate
from dautu.model import Dataset

TODAY = "2026-12-10"


def frame(closes, end=TODAY, volume=1000.0):
    days = pd.bdate_range(end=end, periods=len(closes))
    c = np.asarray(closes, dtype=float)
    return pd.DataFrame({"date": days, "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": volume})


def msgs(issues, level=None):
    return [i.msg for i in issues if level is None or i.level == level]


def test_clean_series_has_no_issues():
    assert validate.check_ohlc("AAA", frame(np.linspace(100, 120, 300)), "HOSE", TODAY) == []


@pytest.mark.parametrize("df", [None, frame([100.0] * 29)])
def test_too_short_is_an_error(df):
    out = validate.check_ohlc("AAA", df, "HOSE", TODAY)
    assert [i.level for i in out] == ["error"] and "quá ít quan sát" in out[0].msg


def test_unsorted_or_duplicate_dates_are_errors():
    df = frame(np.linspace(100, 110, 60))
    shuffled = df.iloc[::-1].reset_index(drop=True)
    assert "không tăng dần" in msgs(validate.check_ohlc("AAA", shuffled, "HOSE", TODAY), "error")[0]
    dup = pd.concat([df, df.iloc[[-1]]], ignore_index=True)
    assert "trùng" in msgs(validate.check_ohlc("AAA", dup, "HOSE", TODAY), "error")[0]


@pytest.mark.parametrize("bad", [0.0, -5.0, np.nan, np.inf])
def test_non_positive_or_missing_close_is_an_error(bad):
    c = np.linspace(100, 110, 60)
    c[30] = bad
    assert "≤ 0" in msgs(validate.check_ohlc("AAA", frame(c), "HOSE", TODAY), "error")[0]


def test_limit_breach_warns_per_exchange_band():
    c = np.full(120, 100.0)
    c[60:] = 109.0                                                        # +9% trong một phiên
    hose = validate.check_ohlc("AAA", frame(c), "HOSE", TODAY)
    assert msgs(hose, "warn") and "quá biên độ 7,5%" in hose[0].msg and "điều chỉnh giá" in hose[0].msg
    assert validate.check_ohlc("AAA", frame(c), "HNX", TODAY) == []        # biên độ HNX 10% → không cảnh báo
    assert msgs(validate.check_ohlc("VNINDEX", frame(c), "index", TODAY, "indices"), "warn")   # chỉ số +9% là bất thường


def test_stale_and_gappy_series_warn():
    old = validate.check_ohlc("AAA", frame(np.linspace(100, 110, 60), end="2026-11-20"), "HOSE", TODAY)
    assert "dữ liệu cũ 20 ngày (phiên cuối 20/11/2026)" in msgs(old, "warn")
    df = frame(np.linspace(100, 110, 80))
    holes = df.drop(index=range(30, 50)).reset_index(drop=True)
    assert any("khoảng trống" in m for m in msgs(validate.check_ohlc("AAA", holes, "HOSE", TODAY), "warn"))


def test_inconsistent_high_low_warns():
    df = frame(np.linspace(100, 110, 100))
    df.loc[10:20, "high"] = df.loc[10:20, "close"] * 0.9                   # giá cao nhất thấp hơn giá đóng cửa
    assert any("không khớp" in m for m in msgs(validate.check_ohlc("AAA", df, "HOSE", TODAY), "warn"))


def test_nav_checks():
    days = pd.bdate_range(end=TODAY, periods=50)
    good = pd.Series(np.linspace(10_000, 10_500, 50), index=days)
    assert validate.check_nav("7", good, TODAY) == []
    assert msgs(validate.check_nav("7", good.iloc[:1], TODAY), "error") == ["không có lịch sử NAV"]
    assert msgs(validate.check_nav("7", None, TODAY), "error") == ["không có lịch sử NAV"]
    neg = good.copy(); neg.iloc[5] = -1
    assert "≤ 0" in msgs(validate.check_nav("7", neg, TODAY), "error")[0]
    jump = good.copy(); jump.iloc[25:] *= 1.2
    assert "đổi quá 12%" in msgs(validate.check_nav("7", jump, TODAY), "warn")[0]
    stale = pd.Series(good.to_numpy(), index=pd.bdate_range(end="2026-11-10", periods=50))
    assert msgs(validate.check_nav("7", stale, TODAY), "warn") == ["NAV cũ 30 ngày"]


def test_cross_check_between_two_sources():
    days = pd.bdate_range(end=TODAY, periods=40)
    a = pd.Series(np.linspace(100, 110, 40), index=days)
    assert validate.cross_check("AAA", a, a * 1.001) == []                 # lệch 0,1%: chấp nhận
    out = validate.cross_check("AAA", a, a * 1.02)
    assert out[0].level == "warn" and "lệch nhau trung bình 1,96% trên 30 phiên" in out[0].msg
    assert validate.cross_check("AAA", a.iloc[:3], a.iloc[:3] * 2) == []    # quá ít ngày chung: không kết luận


def test_check_dataset_and_drop_errors_remove_bad_series():
    ds = demo.build()
    ds.prices["M01"] = ds.prices["M01"].iloc[:10]                          # quá ngắn
    bad = ds.prices["M02"].copy(); bad.loc[bad.index[-5], "close"] = -1.0
    ds.prices["M02"] = bad
    first_fund = next(iter(ds.navs))
    ds.navs[first_fund] = ds.navs[first_fund].iloc[:1]
    ds.indices["HNX"] = ds.indices["HNX"].iloc[::-1].reset_index(drop=True)
    issues = validate.check_dataset(ds)
    errors = {(i.dataset, i.key) for i in issues if i.level == "error"}
    assert errors == {("prices", "M01"), ("prices", "M02"), ("navs", str(first_fund)), ("indices", "HNX")}
    assert validate.drop_errors(ds, issues) == 4
    assert "M01" not in ds.prices and "M02" not in ds.prices and first_fund not in ds.navs and "HNX" not in ds.indices
    assert len(ds.prices) == 38 and validate.drop_errors(ds, issues) == 0   # gọi lại không loại thêm


def test_check_dataset_uses_listing_exchange_for_limits():
    ds = demo.build()
    c = np.full(200, 20_000.0); c[100:] = 21_800.0                         # +9%
    ds.prices = {"M01": frame(c), "M31": frame(c)}                         # M01 ở HOSE, M31 ở HNX
    keys = {i.key for i in validate.check_dataset(ds) if i.dataset == "prices"}
    assert keys == {"M01"}


def test_real_mode_flags_missing_indices_and_thin_nav_coverage(demo_ds):
    ds = Dataset(mode="real", asof=TODAY, funds=demo_ds.funds, navs={k: v for k, v in list(demo_ds.navs.items())[:10]})
    text = msgs(validate.check_dataset(ds), "warn")
    assert "không lấy được chỉ số nào" in text and "chỉ lấy được NAV của 10/24 quỹ" in text


def test_summarize_counts_and_truncates():
    issues = [validate.Issue("error", "prices", "A", "x")] + [validate.Issue("warn", "navs", str(i), "y") for i in range(100)]
    s = validate.summarize(issues, limit=5)
    assert s["errors"] == 1 and s["warnings"] == 100 and len(s["items"]) == 5
    assert s["items"][0] == {"level": "error", "dataset": "prices", "key": "A", "msg": "x"}


# ---------------------------------------------------------------- gói JSON
def test_check_packs_accepts_good_packs(packs):
    assert validate.check_packs(packs) == []


def test_check_packs_reports_missing_files_and_keys(packs):
    broken = {k: v for k, v in packs.items() if k != "funds.json"}
    broken["meta.json"] = {k: v for k, v in packs["meta.json"].items() if k != "asof"}
    found = {(i.key, i.msg) for i in validate.check_packs(broken)}
    assert ("funds.json", "thiếu tệp") in found and ("meta.json", "thiếu khoá asof") in found


def mutate(packs, fn):
    p = copy.deepcopy(packs)
    fn(p)
    return msgs(validate.check_packs(p), "error")


def test_check_packs_catches_bad_values(packs):
    assert any("mode/asof" in m for m in mutate(packs, lambda p: p["meta.json"].update(asof="10/12/2026")))
    assert any("giá/ngày" in m for m in mutate(packs, lambda p: p["stocks.json"]["rows"][0].update(price=0)))
    assert any("ngoài khoảng hợp lý" in m for m in mutate(packs, lambda p: p["stocks.json"]["rows"][0]["ret"].update({"1Y": -1.5})))
    assert any("NAV không hợp lệ" in m for m in mutate(packs, lambda p: p["funds.json"]["rows"][0].update(nav=None)))
    assert any("ngoài [-1, 0]" in m for m in mutate(packs, lambda p: p["funds.json"]["rows"][0].update(mdd=0.2)))
    assert any("số năm không khớp" in m for m in mutate(packs, lambda p: p["channels.json"]["yearly"]["vnindex"].pop()))
    assert any("số tháng không khớp" in m for m in mutate(packs, lambda p: p["channels.json"]["levels"]["gold"].append(1.0)))
    assert any("mã bị trùng" in m for m in mutate(packs, lambda p: p["stocks.json"]["rows"].append(p["stocks.json"]["rows"][0])))
