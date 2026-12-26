"""Bài tổng kết tuần: tính đúng, giữ bài cũ, không khuyến nghị."""
import copy
import json
from datetime import date

import pytest
from helpers import ROOT
from stocks_fixture import StockServer

from dautu import cli, compliance, snapshot, stocks_live, weekly
from dautu.http import FetchError


@pytest.fixture(scope="module")
def pack():
    watch = stocks_live.load_watchlist(ROOT)
    data, _ = stocks_live.collect(watch, StockServer(watch), today=date(2026, 12, 24))
    return stocks_live.build(watch, data, 0.05)


@pytest.fixture()
def snap():
    s = copy.deepcopy(snapshot.load(ROOT))
    days = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18",
            "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
    s["sessions"] = [{"date": d, "vnindex": 1600.0 + i, "vn30": 1700.0 - i, "value": 8000.0 + 100 * i, "foreign": -100.0, "adv": 150, "dec": 150, "unch": 60} for i, d in enumerate(days)]
    s["gold"] = {**s["gold"], "sell": 135500000, "date": "2026-12-26"}
    return s


def test_numbers(snap, pack):
    st = weekly.update([], snap, pack, date(2026, 12, 26))
    assert [r["slug"] for r in st] == ["2026-12-25", "2026-12-18", "2026-12-11"] and weekly.check(st) == []
    r = st[0]
    x = r["indices"][0]
    assert (x["prev"], x["last"], x["pts"]) == (1610.0, 1614.0, 4.0) and len(r["sessions"]) == 4
    assert r["value"]["avg"] == 9250 and r["value_prev"]["avg"] == 8800 and r["foreign"]["sum"] == -400
    assert "value_prev" not in st[2]                                             # tuần đầu cửa sổ có thể thiếu phiên: không so
    s = r["stocks"]
    one = next(q for q in s["gain"] + s["loss"])
    ser = pack["series"][one["symbol"]]
    assert one["chg"] == pytest.approx(ser["v"][-1] / ser["v"][-5] - 1)          # 4 phiên trong tuần, mốc là phiên liền trước
    assert s["up"] + s["down"] + s["flat"] == s["n"] and all(a["chg"] >= b["chg"] for a, b in zip(s["sectors"], s["sectors"][1:]))
    assert r["spot"]["gold"]["value"] == 135500000 and "gold" not in st[1]["spot"]


def test_running_week_is_not_written(snap, pack):
    assert weekly.update([], snap, pack, date(2026, 12, 25))[0]["slug"] == "2026-12-18"


def test_archive_is_kept_and_latest_week_refreshes(snap, pack):
    st = weekly.update([], snap, pack, date(2026, 12, 26))
    marked = json.loads(json.dumps(st))
    marked[1]["mark"] = marked[0]["mark"] = 1
    marked.append({**marked[2], "slug": "2026-09-04"})                           # tuần đã ra khỏi cửa sổ 25 phiên
    snap["sessions"].append({"date": "2026-12-25", "vnindex": 1620.0})
    new = weekly.update(marked, snap, pack, date(2026, 12, 27))
    assert "mark" not in new[0] and len(new[0]["sessions"]) == 5 and new[1]["mark"] == 1 and new[-1]["slug"] == "2026-09-04"
    new[0]["mark"] = 1
    snap["sessions"].append({"date": "2026-12-28", "vnindex": 1625.0})
    again = weekly.update(new, snap, pack, date(2026, 12, 28))
    assert again[0]["mark"] == 1 and again[0]["slug"] == "2026-12-25"            # đã có phiên tuần sau: chốt


def test_previous_distinguishes_missing_from_broken():
    class F:
        def __init__(self, r): self.r = r
        def request(self, *a, **k):
            if isinstance(self.r, Exception):
                raise self.r
            return self.r
    assert weekly.previous(F(FetchError("weekly_prev: HTTP 404 tại x")), "https://x") == []
    for bad in (FetchError("weekly_prev: HTTP 503"), {"oops": 1}):
        with pytest.raises(FetchError):
            weekly.previous(F(bad), "https://x")


def test_text_is_clean_and_descriptive(snap, pack):
    snap["sessions"][-1]["vnindex"] = 1500.0
    for it in weekly.items(weekly.update([], snap, pack, date(2026, 12, 26)), weekly.load_notes(ROOT)):
        assert not compliance.scan_text(it["html"], is_html=True) and "None" not in it["html"] and "nan" not in it["html"].lower().replace("finan", "")
        assert it["title"].startswith("Tổng kết tuần ") and "<script" not in it["html"]


def test_notes_need_sources(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "weekly_notes.yaml").write_text('"2026-12-25": {ahead: [{text: "x"}]}', encoding="utf-8")
    with pytest.raises(ValueError):
        weekly.load_notes(tmp_path)


def test_build_with_weekly_pages(tmp_path, snap, pack):
    st = weekly.update([], snap, pack, date(2026, 12, 26))
    (tmp_path / "w.json").write_text(json.dumps({"reports": st}), encoding="utf-8")
    out = tmp_path / "site"
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--weekly", str(tmp_path / "w.json"), "--out", str(out)]) == 0
    page = (out / "tuan" / "2026-12-25.html").read_text(encoding="utf-8")
    assert "<h1>Tổng kết tuần 21–24/12/2026" in page and 'href="../index.html#tong-ket-tuan"' in page and "wk-line" in page
    assert json.loads((out / weekly.STORE).read_text(encoding="utf-8"))["reports"][0]["slug"] == "2026-12-25"
    assert "tuan/2026-12-25.html" in (out / "sitemap.xml").read_text(encoding="utf-8") and "<rss" in (out / "feed.xml").read_text(encoding="utf-8")
    assert json.loads((out / "data" / "meta.json").read_text(encoding="utf-8"))["weekly"]["slug"] == "2026-12-25"
    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'data-live="api/live"' in index and 'href="feed.xml"' in index
