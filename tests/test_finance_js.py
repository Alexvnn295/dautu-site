"""Đối chiếu chéo: cùng một phép tính, bản Python (pipeline) và bản JavaScript (trình duyệt) phải ra cùng kết quả."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dautu.analytics import core as c

NODE = shutil.which("node")
JS_DIR = Path(__file__).parent / "js"
pytestmark = pytest.mark.skipif(NODE is None, reason="cần Node.js để chạy mã phía trình duyệt")
EPOCH = pd.Timestamp("1970-01-01")


def days(index) -> list[int]:
    return [int(x) for x in (pd.DatetimeIndex(index) - EPOCH).days]


def run_js(cases: dict) -> dict:
    proc = subprocess.run([NODE, str(JS_DIR / "crosscheck.js")], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def material(demo_ds):
    rng = np.random.default_rng(7)
    vn = c.clean(pd.Series(demo_ds.indices["VNINDEX"]["close"].to_numpy(), index=pd.DatetimeIndex(demo_ds.indices["VNINDEX"]["date"])))
    stock = c.clean(pd.Series(demo_ds.prices["M07"]["close"].to_numpy(), index=pd.DatetimeIndex(demo_ds.prices["M07"]["date"])))
    nav = c.clean(next(iter(demo_ds.navs.values())))
    monthly = c.month_end(vn)
    flows = []
    for _ in range(25):
        n = int(rng.integers(2, 40))
        dates = sorted(pd.Timestamp("2015-01-01") + pd.to_timedelta(rng.integers(0, 4000, n), unit="D"))
        amounts = (-rng.uniform(1e6, 5e7, n)).tolist()
        amounts[-1] = float(-sum(amounts[:-1]) * rng.uniform(0.3, 3.0)) or 1.0
        if dates[0] == dates[-1]:
            dates[-1] += pd.Timedelta(days=30)
        flows.append(list(zip(dates, amounts)))
    dca = [(vn, 3e6, None, 0.0), (vn, 5e6, "2019-01-01", 0.001), (stock, 1e6, "2022-06-15", 0.0015), (nav, 2e6, None, 0.0),
           (monthly, 3e6, "2020-12-31", 0.0), (monthly, 1e6, "2016-01-31", 0.0), (vn.iloc[-40:], 1e6, None, 0.0)]
    return {"vn": vn, "stock": stock, "nav": nav, "monthly": monthly, "flows": flows, "dca": dca}


def test_python_and_javascript_agree(material):
    m = material
    asof_days = [pd.Timestamp(d) for d in ("2011-06-01", "2012-01-02", "2015-07-04", "2020-02-29", "2026-12-10", "2030-01-01")]
    cagr_cases = [(100.0, 250.0, 7.5), (350.0, 412.25, 14.94), (10_000.0, 9_500.0, 2.0)]
    fv_cases = [{"principal": 100e6, "monthly": 5e6, "annualRate": 0.08, "years": 15}, {"principal": 0, "monthly": 2e6, "annualRate": 0.065, "years": 30},
                {"principal": 500e6, "monthly": 0, "annualRate": 0.059, "years": 10}]
    cases = {
        "xirr": [[[days([d])[0], a] for d, a in fl] for fl in m["flows"]],
        "dca": [{"t": days(s.index), "v": [float(x) for x in s], "amount": amt, "from": days([start])[0] if start else None, "fee": fee}
                for s, amt, start, fee in m["dca"]],
        "mdd": [[float(x) for x in m[k]] for k in ("vn", "stock", "nav", "monthly")],
        "asof": [{"t": days(m["vn"].index), "v": [float(x) for x in m["vn"]], "day": days([d])[0]} for d in asof_days],
        "cagr": [{"v0": a, "v1": b, "years": y} for a, b, y in cagr_cases],
        "fv": fv_cases,
    }
    js = run_js(cases)

    for fl, got in zip(m["flows"], js["xirr"]):
        want = c.xirr(fl)
        assert (want is None) == (got is None)
        if want is not None:
            assert got == pytest.approx(want, abs=1e-7)

    for (s, amt, start, fee), got in zip(m["dca"], js["dca"]):
        want = c.dca(s, amt, start=start, fee_rate=fee)
        assert want is not None and got is not None
        assert got["n"] == want["n"]
        assert pd.Timestamp(got["first"], unit="D").date().isoformat() == want["first"]
        assert pd.Timestamp(got["last"], unit="D").date().isoformat() == want["last"]
        for key in ("invested", "value", "avg_cost", "lump_value"):
            assert got[key] == pytest.approx(want[key], rel=1e-10), key
        for key in ("total_return", "lump_return", "xirr"):
            assert got[key] == pytest.approx(want[key], abs=1e-7), key

    for key, got in zip(("vn", "stock", "nav", "monthly"), js["mdd"]):
        assert got == pytest.approx(c.max_drawdown(m[key])["mdd"], abs=1e-12)

    for d, got in zip(asof_days, js["asof"]):
        want = c.asof(m["vn"], d)
        assert got == (None if want is None else pytest.approx(want[1]))

    for (a, b, y), got in zip(cagr_cases, js["cagr"]):
        assert got == pytest.approx(c.annualize(b / a - 1, y), abs=1e-12)

    for case, got in zip(fv_cases, js["fv"]):
        rm, n = (1 + case["annualRate"]) ** (1 / 12) - 1, case["years"] * 12
        want = case["principal"] * (1 + rm) ** n + case["monthly"] * ((1 + rm) ** n - 1) / rm
        assert got == pytest.approx(want, rel=1e-10)


def test_dashboard_growth_matches_python(packs):
    """Số "100 triệu thành bao nhiêu" trên trang chủ = mức cuối ÷ mức đầu của chính chuỗi kênh do Python tính."""
    ch = packs["channels.json"]
    base = ch["months"].index("2015-12")
    for key in ("vnindex", "deposit", "gold"):
        lv = ch["levels"][key]
        end = 100e6 * lv[-1] / lv[base]
        years = (pd.Timestamp(ch["last_day"]) - pd.Timestamp("2015-12-31")).days / 365.25
        assert end > 0 and c.annualize(end / 100e6 - 1, years) == pytest.approx((lv[-1] / lv[base]) ** (1 / years) - 1)


@pytest.mark.parametrize("name,count", [("finance.test.js", 16), ("contrast.test.js", 5), ("ambient.test.js", 5), ("commerce.test.js", 6), ("live.test.mjs", 4), ("crypto.test.mjs", 5)])
def test_javascript_unit_tests_pass(name, count):
    proc = subprocess.run([NODE, "--test", "--test-reporter=tap", str(JS_DIR / name)], capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stdout[-3000:]
    assert "# fail 0" in proc.stdout and f"# pass {count}" in proc.stdout
