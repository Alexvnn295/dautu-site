"""Quỹ mở thật: lọc điểm lỗi, đối chiếu với số Fmarket, dự phòng và đưa vào bản dựng."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from dautu import channels, cli, funds_live as fl, pipeline, sitegen
from dautu.http import FetchError

TODAY = dt.date(2026, 12, 27)
DAYS = pd.bdate_range("2021-06-01", "2026-12-24")


def nav(i: int) -> np.ndarray:
    return np.round(12000 * np.exp(np.cumsum(np.random.default_rng(i).normal(0.0002, 0.006, len(DAYS)))), 2)


class Server:
    """Trả dữ liệu mô phỏng theo đúng hình dạng API của Fmarket (27/12/2026)."""

    def __init__(self, n=50, fail=(), paid=()):
        self.n, self.fail, self.paid = n, set(fail), set(paid)

    def request(self, source, url, *, json_body=None, **kw):
        if any(x in url for x in self.fail):
            raise FetchError(f"{source}: giả lập")
        if url.endswith("/products/filter"):
            rows = []
            for i in range(1, self.n + 1):
                v = nav(i)
                base = v[DAYS <= "2025-12-31"][-1]
                rows.append({"id": i, "shortName": f"QT{i:02}", "name": f"Quỹ thử {i}", "nav": v[-1], "managementFee": 1.5, "owner": {"shortName": "CTQLQ thử"},
                             "dataFundAssetType": {"code": ("STOCK", "BOND", "BALANCED")[i % 3]},
                             "productNavChange": {"navToLastYear": round((v[-1] / base - 1) * 100 + (12 if i in self.paid else 0), 2), "updateAt": 1798131600000}})
            return {"data": {"rows": rows}}
        if url.endswith("/get-nav-history"):
            v = nav(json_body["productId"])
            if json_body["productId"] == 1:
                v[700] *= 1.4                                         # điểm nhập sai
            return {"data": [{"navDate": d.date().isoformat(), "nav": float(x)} for d, x in zip(DAYS, v)]}
        return {"data": {"productFeeList": [{"type": "SELL", "fee": 1.5, "beginVolume": 0, "endVolume": 12, "feeUnitType": "MONTH"}]}}


def test_despike_keeps_real_moves():
    days = pd.date_range("2026-01-01", periods=12)
    s, n = fl.despike(pd.Series([100, 101, 100, 140, 141, 101, 100, 99, 100, 101, 100, 100.0], index=days))
    assert n == 2 and s.max() == 101
    s, n = fl.despike(pd.Series([100, 100, 101, 100, 82, 81, 82, 83, 82, 82, 83, 82.0], index=days))      # giảm rồi ở lại mức mới
    assert n == 0
    s, n = fl.despike(pd.Series([100, 94, 88, 82, 77, 80, 84, 88, 90, 92, 93, 94.0], index=days))          # rơi mạnh rồi hồi nhiều phiên
    assert n == 0


@pytest.fixture(scope="module")
def pack():
    data, issues = fl.collect(Server(paid=(4,)))
    assert issues == []
    return fl.build(data, 0.05, TODAY)


def test_build_blanks_funds_that_disagree(pack):
    assert fl.check(pack, TODAY) == []
    rows = {r["code"]: r for r in pack["funds"]["rows"]}
    assert pack["funds"]["dropped"] == 1 and len(rows) == 50 and [k for k, r in rows.items() if r["off"]] == ["QT04"]
    assert rows["QT04"]["ret"]["YTD"] is None and rows["QT04"]["mdd"] is None and rows["QT04"]["nav"] > 0
    v = nav(2)
    assert rows["QT02"]["ret"]["YTD"] == pytest.approx(v[-1] / v[DAYS <= "2025-12-31"][-1] - 1, abs=1e-6)
    s = pack["series"]["2"]
    assert s["t"][-1] == (dt.date(2026, 12, 24) - dt.date(1970, 1, 1)).days and s["v"][-1] == round(v[-1], 1)


def test_check_rejects_thin_or_old_data(pack):
    assert "chỉ có" in fl.check(fl.build(fl.collect(Server(n=20))[0], 0.05, TODAY), TODAY)[0]
    assert any("mới nhất" in x for x in fl.check(pack, dt.date(2027, 1, 20)))
    assert fl.check(fl.build(fl.collect(Server(fail=("filter",)))[0], 0.05, TODAY), TODAY)
    assert "sai cấu trúc" in fl.check({"funds": {}}, TODAY)[0]


def test_groups_and_reference_rows(pack):
    hist = [{"date": d.date().isoformat(), "vnindex": 1000.0 if d.year < 2026 else 900.0} for d in pd.bdate_range("2024-12-30", "2026-12-25")]
    g = fl.groups(pack["funds"]["rows"], hist)
    assert g["vn"]["asof"] == "2026-12-24" and g["vn"]["ytd"] == -0.1 and [k["type"] for k in g["kinds"]] == ["STOCK", "BALANCED", "BOND"]
    ytd = sorted(r["ret"]["YTD"] for r in pack["funds"]["rows"] if r["type"] == "BOND" and not r["off"])
    bond = g["kinds"][2]
    assert bond["n"] == len(ytd) and bond["ytd"] == pytest.approx(np.median(ytd), abs=1e-5) and bond["beat"] == sum(y > -0.1 for y in ytd)
    refs = channels.references(channels.load(pipeline.ROOT), None, None, None, {**pack["funds"], "groups": g})
    assert {r["key"]: r["ytd"] for r in refs}["quy-tp"] == bond["ytd"]


def test_site_opens_the_fund_section(pack, tmp_path, monkeypatch):
    monkeypatch.setattr(fl, "today_vn", lambda: TODAY)
    p = tmp_path / "funds.json"
    p.write_text(json.dumps(pack), encoding="utf-8")
    out = tmp_path / "site"
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--funds", str(p), "--out", str(out)]) == 0
    meta = json.loads((out / "data/meta.json").read_text(encoding="utf-8"))
    assert "funds" not in meta["hidden"] and meta["counts"]["funds"] == 50
    assert len(json.loads((out / "data/series_funds.json").read_text(encoding="utf-8"))) == 50


def test_fetch_falls_back_to_the_live_copy(pack, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fl, "today_vn", lambda: TODAY)
    monkeypatch.setattr(cli, "Fetcher", lambda **k: Server(fail=("filter",)))
    out = tmp_path / "f.json"
    assert cli.main(["funds-fetch", "--out", str(out)]) == 3 and not out.exists()
    monkeypatch.setattr(fl, "previous", lambda f, base: pack)
    assert cli.main(["funds-fetch", "--out", str(out), "--base-url", "https://example.test"]) == 4 and json.loads(out.read_text(encoding="utf-8"))["funds"]["asof"] == "2026-12-24"


def test_menu_lists_each_route_once():
    keys = [k for k, _ in sitegen.NAV]
    assert len(keys) == len(set(keys)) and len(sitegen.MENU) <= 7
