"""Dải giá thật nhập tay (config/snapshot.yaml) chỉ thay dải giá, không đụng tới dữ liệu khác."""
import copy

import pytest

from helpers import ROOT
from dautu import snapshot


def test_repo_snapshot_is_well_formed():
    snap = snapshot.load(ROOT)
    assert snap and snap["asof"] and len(snap["sources"]) >= 3
    b = snapshot.board(snap)
    assert [i["key"] for i in b["indices"]] == ["VNINDEX", "VN30", "HNX", "UPCOM"]
    vni = b["indices"][0]
    raw = snap["indices"][0]                                  # % thay đổi suy từ điểm và điểm thay đổi, không nhập tay
    assert vni["chg_1d"] == pytest.approx(raw["pts_1d"] / (raw["last"] - raw["pts_1d"]))
    assert all(abs(i["chg_1d"]) < 0.07 for i in b["indices"])  # biên độ sàn HOSE ±7%: số vượt là nhập sai
    assert b["spot"]["gold"]["sell"] > b["spot"]["gold"]["buy"] and b["spot"]["usd"]["sell"] > b["spot"]["usd"]["buy"]


def test_apply_adds_board_and_sources_only(packs):
    before = copy.deepcopy(packs)
    out = snapshot.apply(copy.deepcopy(packs), {"asof": "2026-12-11", "sources": ["x"],
                                                "indices": [{"key": "VNINDEX", "name": "VN-Index", "last": 100.0, "pts_1d": 0}]})
    assert out["market.json"]["board"]["indices"][0]["chg_1d"] == 0.0 and out["market.json"]["board"]["real"] is True
    assert out["meta.json"]["snapshot"] == {"asof": "2026-12-11", "sources": ["x"]}
    out["market.json"].pop("board"); out["meta.json"].pop("snapshot")
    assert out == before
    assert snapshot.apply(before, None) is before


def test_missing_file_means_no_snapshot(tmp_path):
    assert snapshot.load(tmp_path) is None


def test_hide_demo_strips_every_demo_number_and_keeps_real_snapshot(packs):
    import copy, json
    from dautu import snapshot
    p = copy.deepcopy(packs)
    snapshot.apply(p, {"asof": "2026-12-11", "indices": [{"key": "VNINDEX", "name": "VN-Index", "last": 1660.1, "pts_1d": -11.93}],
                       "sources": ["thật"]})
    snapshot.hide_demo(p)
    assert p["stocks.json"]["rows"] == [] and p["funds.json"]["rows"] == [] and p["channels.json"]["channels"] == []
    assert p["series_stocks.json"] == p["series_funds.json"] == p["series_indices.json"] == {}
    assert p["market.json"]["indices"] == [] and p["market.json"]["board"]["indices"][0]["last"] == 1660.1
    meta = p["meta.json"]
    assert meta["hidden"] == ["channels", "funds", "stocks"] and set(meta["counts"].values()) == {0}
    assert meta["asof"] == "2026-12-11" and meta["notes"] == [] and meta["health"] == {}
    demo_close = packs["stocks.json"]["rows"][0]["price"]
    assert str(demo_close) not in json.dumps(p, ensure_ascii=False)        # không còn con số mẫu nào lọt ra


def test_repo_snapshot_passes_internal_checks():
    snap = snapshot.load(ROOT)
    assert snapshot.check(snap) == []                          # phiên cuối khớp dải giá, hiệu hai phiên khớp điểm thay đổi
    b = snapshot.board(snap)
    dates = [r["date"] for r in b["sessions"]]
    assert dates == sorted(dates) and dates[-1] == snap["asof"]


def test_sessions_and_checks_catch_typos():
    snap = {"asof": "2026-12-18", "indices": [{"key": "VNINDEX", "name": "VN-Index", "last": 1643.33, "pts_1d": -5.30}],
            "sessions": [{"date": "2026-12-18", "vnindex": 1643.33}, {"date": "2026-12-17", "vnindex": 1648.63}]}
    rows = snapshot.sessions(snap)
    assert [r["date"] for r in rows] == ["2026-12-17", "2026-12-18"] and rows[1]["pts"] == -5.30
    assert rows[1]["chg"] == pytest.approx(-5.30 / 1648.63) and "pts" not in rows[0]
    assert snapshot.check(snap) == []
    bad = copy.deepcopy(snap); bad["sessions"][1]["vnindex"] = 1684.63          # đảo chữ số
    assert any("điểm thay đổi" in e for e in snapshot.check(bad))
    bad = copy.deepcopy(snap); bad["asof"] = "2026-12-19"
    assert any("khác ngày" in e for e in snapshot.check(bad))
    bad = copy.deepcopy(snap); bad["sessions"].append({"date": "2026-12-16", "vnindex": 1400.0})
    assert any("biên độ" in e for e in snapshot.check(bad))


def test_world_gold_conversion_and_premium():
    snap = {"gold": {"buy": 131.5e6, "sell": 135.5e6}, "usd": {"buy": 25850, "sell": 26260},
            "gold_world": {"usd_oz": 3695, "chg_1d": 34, "date": "2026-12-18"}}
    w = snapshot.world_gold(snap)
    expect = 3695 * 37.5 / 31.1034768 * 26260                 # 1 lượng = 37,5 g; 1 ounce = 31,1034768 g
    assert w["vnd_luong"] == pytest.approx(expect, abs=500) and w["premium"] == pytest.approx(135.5e6 - expect, abs=1000)
    assert snapshot.world_gold({"gold_world": {"usd_oz": 3695}})["usd_oz"] == 3695.0      # thiếu tỷ giá: không quy đổi
    assert snapshot.world_gold({}) is None
    assert snapshot.board(snap)["spot"]["gold_world"]["premium"] == w["premium"]


def test_cli_refuses_inconsistent_snapshot(tmp_path, monkeypatch):
    from dautu import cli
    bad = snapshot.load(ROOT); bad["sessions"][-1]["vnindex"] += 1
    monkeypatch.setattr(snapshot, "load", lambda root: bad)
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--out", str(tmp_path / "x")]) == 2
