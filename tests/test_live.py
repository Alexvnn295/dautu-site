"""Lấy số liệu thẳng từ API công khai: phân tích dữ liệu mẫu, đối chiếu nguồn, ghép bản vá."""
from datetime import date

import pytest

from helpers import ROOT
from dautu import snapshot
from dautu.http import FetchError
from dautu.sources import live

# Dữ liệu mẫu lấy theo đúng hình dạng API trả về ngày 22/12/2026
FINFO_VNI = {"data": [
    {"code": "VNINDEX", "date": "2026-12-18", "close": 1643.33, "nmValue": 1.1e13, "accumulatedVal": 1.2e13, "ptValue": 1.0e12,
     "advances": 150, "declines": 160, "noChange": 50},
    {"code": "VNINDEX", "date": "2026-12-21", "close": 1618.66, "nmValue": 9568030166100, "accumulatedVal": 14722362096780,
     "ptValue": 5154332930680, "advances": 57, "declines": 258, "noChange": 40},
]}
FOREIGN = {"data": [{"code": "VNINDEX", "tradingDate": "2026-12-18", "netVal": 107.52e9, "buyVal": 1200e9, "sellVal": 1092.48e9},
                    {"code": "VNINDEX", "tradingDate": "2026-12-21", "netVal": -765.09e9}]}


def _entrade(pairs):
    import datetime as dt
    ts = [int(dt.datetime.fromisoformat(d + "T00:00:00+07:00").timestamp()) for d, _ in pairs]
    return {"t": ts, "c": [c for _, c in pairs]}


def test_parse_finfo_and_foreign():
    p = live.parse_finfo_prices(FINFO_VNI)
    assert p["2026-12-21"]["close"] == 1618.66 and p["2026-12-21"]["adv"] == 57
    f = live.parse_finfo_foreign(FOREIGN)
    assert f == {"2026-12-18": pytest.approx(107.52e9), "2026-12-21": pytest.approx(-765.09e9)}
    bad = {"data": [{"tradingDate": "2026-12-21", "netVal": 5e9, "buyVal": 100e9, "sellVal": 300e9}]}
    assert live.parse_finfo_foreign(bad) == {}                       # trường trong bản ghi tự mâu thuẫn → bỏ
    assert live.parse_finfo_prices(None) == {} and live.parse_finfo_foreign({"data": None}) == {}


def test_entrade_dates_are_vietnam_days():
    assert live.parse_entrade_closes(_entrade([("2026-12-21", 1618.66)])) == {"2026-12-21": 1618.66}


def test_build_sessions_cross_checks():
    prices = {"VNINDEX": live.parse_finfo_prices(FINFO_VNI),
              "VN30": {"2026-12-21": {"close": 1709.03}}, "HNX": {"2026-12-21": {"close": 238.68}}}
    checks = {"VNINDEX": {"2026-12-21": 1618.66, "2026-12-18": 1643.33}, "VN30": {"2026-12-21": 1709.03},
              "HNX": {"2026-12-21": 240.00}}
    issues = []
    rows = live.build_sessions(prices, live.parse_finfo_foreign(FOREIGN), checks, issues)
    last = rows[-1]
    assert last == {"date": "2026-12-21", "vnindex": 1618.66, "vn30": 1709.03, "value": 9568.03, "foreign": -765.09,
                    "adv": 57, "dec": 258, "unch": 40}               # HNX lệch nguồn đối chiếu → bỏ, không đoán
    assert any("HNX" in i for i in issues)
    checks["VNINDEX"]["2026-12-21"] = 1600.0
    rows = live.build_sessions(prices, {}, checks, [])
    assert [r["date"] for r in rows] == ["2026-12-18"]               # VN-Index lệch → bỏ cả phiên


def test_inconsistent_value_left_blank():
    raw = {"data": [{"date": "2026-12-21", "close": 1618.66, "nmValue": 9.0e12, "accumulatedVal": 1.47e13, "ptValue": 5.1e12}]}
    issues = []
    rows = live.build_sessions({"VNINDEX": live.parse_finfo_prices(raw)}, {}, {"VNINDEX": {"2026-12-21": 1618.66}}, issues)
    assert "value" not in rows[0] and issues


@pytest.mark.parametrize("raw,want", [(135_500_000, 135_500_000), (13_550_000, 135_500_000), (13_550, 135_500_000), (5, None), (None, None)])
def test_gold_units(raw, want):
    assert live.to_dong_per_luong(raw) == want


def test_gold_parsers():
    assert live.parse_giavang_sjc({"data": [{"type_code": "SJL1L10", "buy": 131500000, "sell": 135500000}]}) == {"buy": 131500000, "sell": 135500000}
    assert live.parse_giavang_sjc({"data": [{"type_code": "XAUUSD", "buy": 1, "sell": 2}]}) is None
    assert live.parse_gold_api({"price": 3617.09}) == 3617.09
    assert live.parse_gold_api({"price": 36.17}) is None


class FakeFetcher:
    """Trả dữ liệu mẫu theo đoạn trong URL/tham số; nguồn không có mẫu thì báo lỗi như mất mạng."""

    def __init__(self, routes):
        self.routes = routes

    def request(self, source, url, params=None, **kw):
        key = url + " " + " ".join(f"{k}={v}" for k, v in (params or {}).items())
        for frag, payload in self.routes.items():
            if all(part in key for part in frag.split("&&")):
                return payload
        raise FetchError(f"{source}: không có mẫu cho {key}")


def _routes():
    return {
        "vnmarket_prices&&code:VNINDEX": FINFO_VNI,
        "vnmarket_prices&&code:VN30": {"data": [{"date": "2026-12-18", "close": 1730.0}, {"date": "2026-12-21", "close": 1709.03}]},
        "vnmarket_prices&&code:HNX": {"data": [{"date": "2026-12-18", "close": 240.0}, {"date": "2026-12-21", "close": 238.68}]},
        "vnmarket_prices&&code:UPCOM": {"data": [{"date": "2026-12-18", "close": 120.0}, {"date": "2026-12-21", "close": 119.66}]},
        "foreigns": FOREIGN,
        "index&&symbol=VNINDEX": _entrade([("2026-12-18", 1643.33), ("2026-12-21", 1618.66)]),
        "index&&symbol=VN30": _entrade([("2026-12-21", 1709.03)]),
        "last-price": {"data": [{"type_code": "SJL1L10", "buy": 131500000, "sell": 135500000}]},
        "btmc": {"DataList": {"Data": [{"@n_1": "VÀNG MIẾNG SJC", "@pb_1": "13150000", "@ps_1": "13550000"}]}},
        "gold-api": {"price": 3617.09},
        "exchangerates": {"Data": [{"currencyCode": "USD", "cash": "25930", "transfer": "25960", "sell": "26340"}]},
    }


def test_build_patch_merges_into_repo_snapshot():
    snap = snapshot.load(ROOT)
    patch, issues = live.build_patch(snap, FakeFetcher(_routes()), today=date(2026, 12, 22))
    assert patch["sessions"][-1]["date"] == "2026-12-21" and patch["sessions"][-1]["value"] == 9568.03
    assert patch["gold"]["sell"] == 135_500_000 and patch["usd"] == {"buy": 25930, "sell": 26340, "date": "2026-12-22"}
    assert patch["gold_world"]["usd_oz"] == 3617.09 and "VNDirect" in patch["sources"][0]
    new = snapshot.update(snap, patch)
    assert snapshot.check(new) == [] and snapshot.sanity(new) == []
    assert new["asof"] == max(snap["asof"], "2026-12-21")


def test_build_patch_skips_what_fails():
    routes = _routes()
    for k in ("btmc", "gold-api", "exchangerates"):
        routes.pop(k)
    routes["last-price"] = {"data": [{"type_code": "SJL1L10", "buy": 100_000_000, "sell": 140_000_000}]}
    routes["btmc"] = {"DataList": {"Data": [{"@n_1": "VÀNG MIẾNG SJC", "@pb_1": "13150000", "@ps_1": "13550000"}]}}
    patch, issues = live.build_patch(snapshot.load(ROOT), FakeFetcher(routes), today=date(2026, 12, 22))
    assert "gold" not in patch and "usd" not in patch and "gold_world" not in patch   # lệch hoặc lỗi → không cập nhật
    assert "sessions" in patch and len(issues) >= 3


def test_no_cross_check_no_sessions():
    routes = {k: v for k, v in _routes().items() if not k.startswith("index&&")}
    patch, issues = live.build_patch(snapshot.load(ROOT), FakeFetcher(routes), today=date(2026, 12, 22))
    assert "sessions" not in patch and any("đối chiếu VN-Index" in i for i in issues)


def test_carry_ref_uses_previous_day_not_previous_fetch():
    d = date(2026, 12, 24)
    assert live.carry_ref({"sell": 135e6, "date": "2026-12-23"}, "sell", d) == 135e6            # sang ngày mới: giá hôm qua là mốc
    assert live.carry_ref({"sell": 136e6, "date": "2026-12-24", "ref": 135e6}, "sell", d) == 135e6   # cùng ngày: giữ mốc
    assert live.carry_ref({"sell": 136e6, "date": "2026-12-24"}, "sell", d) is None               # cùng ngày, chưa có mốc
    assert live.carry_ref({"sell": 130e6, "date": "2026-12-17"}, "sell", d) is None               # cách quá 4 ngày
    assert live.carry_ref(None, "sell", d) is None


def test_gold_change_is_against_yesterday():
    snap = snapshot.load(ROOT)
    snap["gold"] = {"buy": 130_000_000, "sell": 134_000_000, "chg_1d": 0, "date": "2026-12-21"}
    snap["gold_world"] = {"usd_oz": 3600.0, "chg_1d": 0, "date": "2026-12-17"}
    patch, _ = live.build_patch(snap, FakeFetcher(_routes()), today=date(2026, 12, 22))
    assert patch["gold"]["chg_1d"] == 1_500_000 and patch["gold"]["ref"] == 134_000_000
    assert patch["gold_world"]["chg_1d"] == 0 and "ref" not in patch["gold_world"]             # mốc cũ 5 ngày: không tính
    again = snapshot.update(snap, patch)
    patch2, _ = live.build_patch(again, FakeFetcher(_routes()), today=date(2026, 12, 22))
    assert patch2["gold"]["chg_1d"] == 1_500_000                                               # lần lấy thứ hai trong ngày: vẫn so với hôm qua
    assert "ref: 134000000" in snapshot.render(snapshot.update(again, patch2))


def test_pick_base_prefers_newer_valid_live_snapshot():
    repo = snapshot.load(ROOT)
    newer = snapshot.update(repo, {"sessions": [{"date": "2026-12-22", "vnindex": 1620.0, "vn30": 1710.0, "hnx": 239.0, "upcom": 120.0}]})
    assert live.pick_base(repo, FakeFetcher({"snapshot.json": newer}), "https://x/data/snapshot.json") is not repo
    older = dict(repo, asof="2026-12-01")
    assert live.pick_base(repo, FakeFetcher({"snapshot.json": older}), "https://x/data/snapshot.json") is repo
    broken = dict(newer, indices=[dict(newer["indices"][0], last=1.0)] + newer["indices"][1:])
    assert live.pick_base(repo, FakeFetcher({"snapshot.json": broken}), "https://x/data/snapshot.json") is repo
    assert live.pick_base(repo, FakeFetcher({}), "https://x/data/snapshot.json") is repo         # không đọc được → repo


def test_intraday_session_is_not_taken_before_close():
    from datetime import datetime
    routes = _routes()
    patch, _ = live.build_patch(snapshot.load(ROOT), FakeFetcher(routes), today=date(2026, 12, 21), closed=False)
    assert all(s["date"] < "2026-12-21" for s in patch["sessions"])          # số tạm trong phiên: không lấy
    assert not live.session_closed(datetime.fromisoformat("2026-12-24T10:22:00+07:00"))
    assert live.session_closed(datetime.fromisoformat("2026-12-24T16:45:00+07:00"))
    assert live.session_closed(datetime.fromisoformat("2026-12-24T09:45:00+00:00"))          # 16:45 giờ VN


def test_drop_open_session_from_base():
    snap = snapshot.update(snapshot.load(ROOT), {"sessions": [{"date": "2026-12-31", "vnindex": 1600.0, "vn30": 1700.0,
                                                               "hnx": 240.0, "upcom": 120.0}]})
    out = live.drop_open_session(snap, date(2026, 12, 31), closed=False)
    assert out["asof"] < "2026-12-31" and snapshot.check(out) == []
    assert live.drop_open_session(snap, date(2026, 12, 31), closed=True) is snap


def test_placeholder_row_of_halted_exchange_is_ignored():
    """24/12/2026: HNX tạm ngừng để chuyển sang HOSE, API vẫn trả một dòng khối lượng 0 lặp lại giá hôm trước."""
    days = {"2026-12-23": 245.72, "2026-12-24": 245.72}
    hnx = live.parse_finfo_prices({"data": [{"date": d, "close": c, "accumulatedVol": 0 if d.endswith("24") else 5e7} for d, c in days.items()]})
    vni = {d: {"close": v} for d, v in (("2026-12-23", 1605.59), ("2026-12-24", 1571.11))}
    rows = live.build_sessions({"VNINDEX": vni, "HNX": hnx}, {}, {"VNINDEX": {d: v["close"] for d, v in vni.items()}, "HNX": days}, [])
    assert rows[0]["hnx"] == 245.72 and "hnx" not in rows[1]


def test_index_without_last_session_leaves_the_board_and_can_return():
    snap = snapshot.load(ROOT)
    day = lambda d, v, **k: {"sessions": [{"date": d, "vnindex": v, "vn30": 1700.0, "upcom": 120.0, **k}]}   # noqa: E731
    halted = snapshot.update(snap, day("2026-12-30", 1600.0))
    assert snapshot.check(halted) == [] and "HNX" not in [i["key"] for i in snapshot.board(halted)["indices"]]
    back = snapshot.update(halted, day("2026-12-31", 1601.0, hnx=250.0))
    hnx = next(i for i in snapshot.board(back)["indices"] if i["key"] == "HNX")
    before = [s["hnx"] for s in snap["sessions"] if "hnx" in s][-1]
    assert hnx["last"] == 250.0 and hnx["pts_1d"] == pytest.approx(250.0 - before, abs=0.006)
