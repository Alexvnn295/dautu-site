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
