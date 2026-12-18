"""Dự báo thời tiết cho giao diện theo mùa: phân loại, gộp theo ngày giờ Việt Nam, xử lý lỗi, đưa vào meta.json."""
from datetime import datetime, timedelta, timezone

import pytest

from dautu import snapshot
from dautu.http import FetchError
from dautu.sources import weather as W


def met(rows):
    return {"properties": {"timeseries": rows}}


def hour(t_utc: datetime, temp: float, symbol: str | None = None, rain: float = 0.0):
    data = {"instant": {"details": {"air_temperature": temp}}}
    if symbol is not None:
        data["next_1_hours"] = {"summary": {"symbol_code": symbol}, "details": {"precipitation_amount": rain}}
    return {"time": t_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": data}


def day(date_vn: str, symbol: str, rain_per_hour: float = 0.0, base: float = 25.0):
    """24 giờ của một ngày theo giờ Việt Nam (00:00 VN = 17:00 UTC hôm trước)."""
    start = datetime.fromisoformat(date_vn).replace(tzinfo=timezone(timedelta(hours=7))).astimezone(timezone.utc)
    return [hour(start + timedelta(hours=h), base + (h % 12), symbol, rain_per_hour) for h in range(24)]


@pytest.mark.parametrize("symbols,rain,kind", [
    (["clearsky_day"] * 8 + ["cloudy"] * 3, 0.0, "nang"),
    (["fair_day"] * 3 + ["cloudy"] * 5, 0.0, "may"),
    (["lightrain"] * 4 + ["cloudy"] * 6, 1.2, "mua"),
    (["lightrain"] * 2 + ["cloudy"] * 6, 0.4, "may"),             # mưa vặt dưới 1 mm cả ban ngày → vẫn là mây
    (["cloudy", "rainandthunder"], 0.2, "giong"),
    ([], 0.0, "may"),
])
def test_classify(symbols, rain, kind):
    assert W.classify(symbols, rain) == kind


def test_parse_met_groups_by_vietnam_day_and_daytime():
    rows = day("2026-12-13", "clearsky_day") + day("2026-12-14", "heavyrain", rain_per_hour=0.5)
    out = W.parse_met(met(rows))
    assert [d["date"] for d in out] == ["2026-12-13", "2026-12-14"]
    assert out[0]["kind"] == "nang" and out[0]["tmax"] == 36.0 and out[0]["tmin"] == 25.0
    assert out[1]["kind"] == "mua" and out[1]["rain_mm"] == 6.5          # chỉ tính 06:00–18:00 → 13 giờ × 0,5 mm


def test_parse_met_drops_sparse_tail_and_bad_rows():
    rows = day("2026-12-13", "cloudy") + [hour(datetime(2026, 12, 20, 0, tzinfo=timezone.utc), 20.0, "cloudy")]
    rows.append({"time": "hỏng", "data": {}})
    assert [d["date"] for d in W.parse_met(met(rows))] == ["2026-12-13"]
    assert W.parse_met({}) == [] and W.parse_met(None) == []


class FakeFetcher:
    def __init__(self, by_lat):
        self.by_lat, self.calls = by_lat, []

    def request(self, source, url, **kw):
        self.calls.append(kw)
        got = self.by_lat.get(kw["params"]["lat"])
        if isinstance(got, Exception):
            raise got
        return got


def test_fetch_sends_identifying_user_agent_and_skips_failed_city():
    f = FakeFetcher({10.7769: met(day("2026-12-13", "clearsky_day")), 21.0285: FetchError("hết thời gian")})
    out = W.fetch(f)                     # một thành phố lỗi thì bỏ thành phố đó
    assert list(out["cities"]) == ["hcm"] and out["source"] == W.SOURCE
    with pytest.raises(FetchError):      # mọi thành phố đều lỗi → báo lên để pipeline ghi chú
        W.fetch(FakeFetcher({10.7769: FetchError("a"), 21.0285: FetchError("b")}))
    assert all("dautu-site" in c["headers"]["User-Agent"] for c in f.calls)
    assert W.fetch(FakeFetcher({10.7769: met([]), 21.0285: met([])})) == {}


def test_snapshot_climate_only_fills_gap():
    snap = {"asof": "2026-12-11", "climate": {"source": "tay", "cities": {}}}
    packs = {"market.json": {}, "meta.json": {}}
    snapshot.apply(packs, snap)
    assert packs["meta.json"]["climate"]["source"] == "tay"
    packs = {"market.json": {}, "meta.json": {"climate": {"source": "MET"}}}
    snapshot.apply(packs, snap)
    assert packs["meta.json"]["climate"]["source"] == "MET"
