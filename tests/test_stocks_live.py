"""Danh mục cổ phiếu theo dõi: đọc cấu hình, đối chiếu hai nguồn giá, quy chỉ số về cùng ngày, đưa vào bản dựng."""
import json

import pandas as pd
import pytest

from helpers import ROOT
from stocks_fixture import DAYS, TODAY, StockServer, path
from dautu import cli, compliance, stocks_live as sl


@pytest.fixture(scope="module")
def watch():
    return sl.load_watchlist(ROOT)


@pytest.fixture(scope="module")
def pack(watch):
    data, issues = sl.collect(watch, StockServer(watch), today=TODAY)
    assert issues == []
    return sl.build(watch, data, 0.068)


def test_watchlist_config(watch, tmp_path):
    assert len(watch["vn30"]) == 30 and {"MCH", "TCX", "BSR"} <= set(watch["vn30"]) and not {"PLX", "TPB", "DGC"} & set(watch["vn30"])
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "watchlist.yaml").write_text("vn30: [FPT]\nothers: [FPT]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="trùng"):
        sl.load_watchlist(tmp_path)


def test_pack_is_complete_and_valid(watch, pack):
    st = pack["stocks"]
    assert sl.check(pack, len(watch["codes"])) == [] and len(st["rows"]) == len(watch["codes"]) and st["asof"] == "2026-12-24"
    r = next(x for x in st["rows"] if x["symbol"] == "FPT")
    v = path("FPT")
    assert r["price"] == pytest.approx(v[-1] * 1000) and r["vn30"] and not r["stale"]
    assert r["pe"] == pytest.approx(v[-1] / 4, rel=1e-3) and r["div_yield"] == pytest.approx(1 / v[-1], rel=1e-3)   # quy về giá mới nhất
    assert r["fr_1d"] == pytest.approx(((len(DAYS) - 1) % 5 - 2) * 3) and r["roe"] is not None and r["fa_period"] == "2026Q3"
    assert len(r["spark"]) == 20 and next(x for x in st["rows"] if x["symbol"] == "DMX")["sector"] == "Bán buôn và Bán lẻ"
    s = pack["series"]["FPT"]
    assert len(s["t"]) == len(s["v"]) == len(DAYS) and len(s["vol"]) == 250 and len(s["fr"]["d"]) == 20
    json.dumps(pack, allow_nan=False)


def test_price_mismatch_switches_to_second_source_or_drops(watch):
    data, issues = sl.collect(watch, StockServer(watch, bad_price=["FPT"]), today=TODAY)
    assert any("FPT" in i and "VNDirect thay DNSE" in i for i in issues)
    assert float(data["prices"]["FPT"]["close"].iloc[-1]) == pytest.approx(path("FPT")[-1] * 1000)
    data, issues = sl.collect(watch, StockServer(watch, bad_price=["FPT"], no_finfo_history=True), today=TODAY)
    assert "FPT" not in data["prices"] and any("Bỏ khỏi" in i and "FPT" in i for i in issues)


def test_open_session_is_excluded(watch):
    data, _ = sl.collect(watch, StockServer(watch), today=TODAY, closed=False)
    assert str(data["prices"]["FPT"]["date"].iloc[-1].date()) == "2026-12-23" and max(data["foreign"]["FPT"]) == "2026-12-23"


def test_sources_down(watch):
    data, issues = sl.collect(watch, StockServer(watch, fail=["finfo"]), today=TODAY)      # không có nguồn đối chiếu nhưng DNSE vẫn chạy
    assert len(data["prices"]) == len(watch["codes"]) and issues
    p = sl.build(watch, data, 0.068)
    assert p["stocks"]["rows"][0]["pe"] is None and sl.check(p, len(watch["codes"])) == []
    data, _ = sl.collect(watch, StockServer(watch, fail=["finfo", "entrade"]), today=TODAY)
    assert sl.check(sl.build(watch, data, 0.068), len(watch["codes"]))                       # trống → không đạt


def test_rescale_drops_meaningless_ratios():
    df = pd.DataFrame({"date": pd.to_datetime(["2026-12-23", "2026-12-24"]), "close": [100.0, 110.0]})
    out = sl.rescale({"pe": ("2026-12-23", -5.0), "pb": ("2026-12-23", 2.0), "market_cap": ("2026-12-01", 9.0), "dividend_yield": ("2026-12-23", 0.055)}, df)
    assert out == {"pb": pytest.approx(2.2), "dividend_yield": pytest.approx(0.05)}


def test_parsers_skip_bad_rows():
    assert sl.parse_foreign({"data": [{"code": "FPT", "tradingDate": "2026-12-23", "netVal": 1e9, "buyVal": 5e10, "sellVal": 1e10}]}) == {}
    assert sl.parse_ratios({"data": [{"code": "FPT", "itemCode": "51006", "value": 8, "reportDate": "2026-12-22"},
                                     {"code": "FPT", "itemCode": 51006.0, "value": 9, "reportDate": "2026-12-23"}, {"itemCode": "1"}]}) == {"FPT": {"pe": ("2026-12-23", 9.0)}}
    assert sl.parse_adj_closes(None) == {} and sl.parse_adj_closes({"data": [{"code": "A", "date": "2026-12-23", "adClose": 0}]}) == {}


def test_build_with_stocks_pack(pack, tmp_path):
    f, out = tmp_path / "p.json", tmp_path / "site"
    f.write_text(json.dumps(pack), encoding="utf-8")
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--stocks", str(f), "--out", str(out)]) == 0
    meta = json.loads((out / "data/meta.json").read_text(encoding="utf-8"))
    assert meta["hidden"] == ["channels", "funds"] and meta["counts"]["stocks"] == len(pack["stocks"]["rows"])
    assert json.loads((out / "data/ma/FPT.json").read_text())["v"] and compliance.scan_dir(out) == []
    f.write_text(json.dumps({"stocks": {"rows": []}, "series": {}}), encoding="utf-8")                  # gói hỏng → ẩn mục như cũ
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--stocks", str(f), "--out", str(out)]) == 0
    assert "stocks" in json.loads((out / "data/meta.json").read_text(encoding="utf-8"))["hidden"]


def test_hnx_becomes_hose_after_transfer_and_notice_expires(watch):
    from datetime import date
    a, _ = sl.collect(watch, StockServer(watch), today=TODAY)
    b, _ = sl.collect(watch, StockServer(watch), today=date(2026, 12, 28))
    assert "HNX" in set(a["listing"]["exchange"]) and "HNX" not in set(b["listing"]["exchange"])
    assert sl.build(watch, a, 0.068)["stocks"]["notices"] and not sl.build(watch, {**a, "today": date(2027, 1, 5)}, 0.068)["stocks"]["notices"]
