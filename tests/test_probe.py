"""Công cụ thăm dò nguồn dữ liệu, kiểm thử hoàn toàn không mạng (Fetcher ở chế độ offline hoặc mạng giả)."""
import importlib.util
import json
from pathlib import Path

import pandas as pd

from helpers import ROOT
from dautu.http import Fetcher

spec = importlib.util.spec_from_file_location("probe", ROOT / "tools" / "probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_shape_summarises_without_copying_data():
    payload = {"data": [{"symbol": "FPT", "t": list(range(500)), "nested": {"a": {"b": {"c": 1}}}}], "ok": True}
    s = probe.shape(payload)
    assert s == {"data": {"list": 1, "item": {"symbol": "str", "t": {"list": 500, "item": "int"}, "nested": "dict(1)"}}, "ok": "bool"}     # sâu quá 3 tầng thì chỉ ghi kích thước
    assert probe.shape([]) == {"list": 0, "item": None}


def test_describe_and_useful():
    df = pd.DataFrame({"date": pd.to_datetime(["2026-12-09", "2026-12-10"]), "close": [10.0, 11.0]})
    assert probe.describe(df) == {"type": "DataFrame", "rows": 2, "columns": ["date", "close"], "first": "2026-12-09", "last": "2026-12-10", "last_close": 11.0}
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2026-12-09", "2026-12-10"]))
    assert probe.describe(s)["last_value"] == 2.0 and probe.describe({"a": df})["type"] == "dict[DataFrame]"
    assert probe.describe({"USD": {"sell": 1}})["size"] == 1 and probe.describe([1, 2, 3])["size"] == 3
    assert probe.useful(df) and not probe.useful(pd.Series(dtype=float)) and not probe.useful({}) and probe.useful(5) and not probe.useful(None)


def test_offline_run_reports_every_source_as_failed_without_crashing(tmp_path, capsys):
    report = probe.run(Fetcher(offline=True), tmp_path, today="2026-12-10")
    assert report["summary"]["ok"] == 0 and report["summary"]["total"] == 25 and report["summary"]["publishable"] is False
    assert report["summary"]["core"] == {"indices": False, "stocks": False, "funds": False}
    assert all("FetchError" in r["error"] for r in report["checks"])
    saved = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert saved["today_vn"] == "2026-12-10" and len(saved["checks"]) == 25
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "Đạt 0/25 phép thử" in md and md.count("| LỖI |") == 25
    assert list((tmp_path / "raw").iterdir()) == []                        # không có phản hồi nào để lưu


def test_run_with_fake_network_marks_working_sources(tmp_path, route_fetcher):
    t = int(pd.Timestamp("2026-12-09T17:00:00Z").timestamp())
    bars = {"t": [t - 86400, t], "o": [1, 1], "h": [1, 1], "l": [1, 1], "c": [1250.5, 1262.25], "v": [1, 1]}
    routes = {
        "gap-chart": lambda url, kw: [{"symbol": s, **bars} for s in kw["json_body"]["symbols"]],
        "products/filter": {"data": {"rows": [{"id": 23, "shortName": "DCDS", "dataFundAssetType": {"code": "STOCK"}}]}},
        "get-nav-history": {"data": [{"navDate": "2026-12-09", "nav": 100.0}, {"navDate": "2026-12-10", "nav": 101.0}]},
        "/res/products/": {"data": {"productTopHoldingList": []}},           # gọi được nhưng rỗng → không tính là đạt
        "FP.CPI.TOTL.ZG": [{}, [{"date": "2025", "value": 3.3}]],
    }
    report = probe.run(route_fetcher(routes), tmp_path, today="2026-12-10")
    by = {r["check"]: r for r in report["checks"]}
    assert by["Chỉ số (Vietcap)"]["ok"] and by["Chỉ số (Vietcap)"]["parsed"]["keys"] == ["VNINDEX", "VN30", "HNX", "UPCOM"]
    assert by["Chỉ số (Vietcap)"]["parsed"]["each"]["VNINDEX"]["last"] == "2026-12-10"
    assert by["NAV quỹ (Fmarket)"]["ok"] and by["NAV quỹ (Fmarket)"]["parsed"]["last_value"] == 101.0
    assert not by["Danh mục quỹ (Fmarket)"]["ok"] and "cấu trúc phản hồi có thể đã đổi" in by["Danh mục quỹ (Fmarket)"]["error"]
    assert by["Lạm phát (World Bank)"]["ok"] and not by["Tỷ giá (Vietcombank)"]["ok"]
    assert report["summary"]["core"] == {"indices": True, "stocks": True, "funds": True} and report["summary"]["publishable"]
    raw = sorted(p.name for p in (tmp_path / "raw").iterdir())
    assert len(raw) == report["summary"]["ok"] + 1 and raw[0] == "00_vci_ohlc.json"
    first = json.loads((tmp_path / "raw" / raw[0]).read_text(encoding="utf-8"))
    assert first["shape"]["list"] == 4 and first["shape"]["item"]["c"] == {"list": 2, "item": "float"}
