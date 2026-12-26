"""Mục Crypto: lấy và đối chiếu giá, chỉ số tính đúng, gói cũ dùng lại được, trang dựng ra sạch."""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pytest

from dautu import cli, compliance, crypto
from dautu.http import FetchError

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 26, 17, 0, tzinfo=timezone.utc)
TODAY = crypto.day(NOW.date())


def wave(i, base):
    return base * (1 + 0.2 * math.sin(i / 40)) * (1 + i / 4000)


class Fake:
    """Nguồn giả: mỗi đồng một dãy giá khác nhau; bật ``down`` để một máy chủ hỏng."""

    def __init__(self, cfg, down=(), odd=None, stale=None, days=1000):
        self.px = {c["symbol"]: [wave(i, 10.0 + n) for i in range(days)] for n, c in enumerate(cfg["coins"])}
        self.down, self.odd, self.stale, self.ids = down, odd, stale, {c["coingecko"]: c["symbol"] for c in cfg["coins"]}

    def request(self, source, url, params=None, **_):
        if any(d in url for d in self.down):
            raise FetchError("hỏng")
        if "klines" in url:
            s = params["symbol"][:-4]
            v, last = self.px[s], TODAY - (30 if s == self.stale else 1)
            rows = [[(last - len(v) + 1 + i) * 86400000, "0", "0", "0", str(x), "1", 0, "5000000"] for i, x in enumerate(v)]
            return [*rows, [TODAY * 86400000, "0", "0", "0", "999999", "1", 0, "1"]]                                          # nến hôm nay chưa khép
        if url.endswith("/products/stats"):
            return {f"{s}-USD": {"stats_24hour": {"low": str(v[-1] * (3 if s == self.odd else 0.98)), "high": str(v[-1] * (3.1 if s == self.odd else 1.02)), "last": str(v[-1]), "open": str(v[-1])}} for s, v in self.px.items()}
        if "/candles" in url:
            v, a, b = self.px[url.split("/")[-2][:-4]], *(crypto.day(datetime.fromisoformat(params[k][:10]).date()) for k in ("start", "end"))
            return [[d * 86400, 1, 1, 1, v[d - TODAY], 1] for d in range(a, b + 1) if -len(v) <= d - TODAY < 0]
        if "coins/markets" in url:
            return [{"id": i, "current_price": self.px[s][-1], "market_cap": 1e9 * (n + 1)} for n, (i, s) in enumerate(self.ids.items())]
        return {"data": {"total_market_cap": {"usd": 1.79e12}, "market_cap_percentage": {"btc": 55.3}, "updated_at": TODAY * 86400}}


@pytest.fixture(scope="module")
def cfg():
    return crypto.load(ROOT)


@pytest.fixture(scope="module")
def pack(cfg):
    return crypto.collect(cfg, Fake(cfg), NOW)[0]


def test_collect_uses_closed_days_only(cfg, pack):
    assert pack["asof"] == "2026-12-25" and pack["source"] == "Binance" and len(pack["series"]) == len(cfg["coins"]) and not crypto.check(pack, cfg)
    assert max(pack["series"]["BTC"]) < 100 and pack["caps"]["BTC"] == 1.0 and pack["global"] == {"cap": 1790.0, "btc": 55.3, "date": "2026-12-26"}


def test_mismatch_stale_and_fallback(cfg):
    p, notes = crypto.collect(cfg, Fake(cfg, odd="XRP", stale="ADA", down=("coingecko",)), NOW)
    assert "XRP" not in p["series"] and any("XRP" in n and "lệch" in n for n in notes)                        # hai sàn lệch nhau: không đăng
    assert "ADA" in p["series"] and p["source"] == "Binance và Coinbase" and p["caps"] == {} and p["global"] is None  # chuỗi cũ: lấy từ Coinbase
    q, _ = crypto.collect(cfg, Fake(cfg, down=("binance",)), NOW)
    assert q["source"] == "Coinbase" and not crypto.check(q, cfg)
    r, _ = crypto.collect(cfg, Fake(cfg, down=("binance", "coinbase")), NOW)
    assert crypto.check(r, cfg)


def test_numbers_match_definitions(cfg, pack):
    b, r = pack["series"]["BTC"], next(x for x in crypto.rows(pack, cfg) if x["symbol"] == "BTC")
    assert r["ret"]["1D"] == round(b[-1] / b[-2] - 1, 5) and r["ret"]["YTD"] == round(b[-1] / b[-360] - 1, 5)        # 31/12 tới 25/12 là 359 ngày
    assert r["high"] == max(b) and r["off_high"] == round(b[-1] / max(b) - 1, 4)
    worst = min(b[j] / max(b[:j + 1]) - 1 for j in range(len(b)))
    assert r["drawdown"]["x"] == round(worst, 4) and r["drawdown"]["from"] < r["drawdown"]["to"]
    m = crypto.months(pack)
    assert len(m) == 12 and m[-1]["label"] == "12/26" and abs(math.prod(1 + x["chg"] for x in m) - (1 + r["ret"]["YTD"])) < 2e-3
    e = crypto.reaction(pack, crypto.EPOCH.fromisoformat("2026-12-05"))
    assert abs(e["d1"] - (b[-21] / b[-22] - 1)) < 1e-12 and abs(e["d7"] - (b[-14] / b[-22] - 1)) < 1e-12 and crypto.reaction(pack, crypto.EPOCH.fromisoformat("2027-01-03")) is None


def test_page_is_clean_and_neutral(cfg, pack):
    it = crypto.item(cfg, pack)
    h = it["page"]["html"]
    assert not compliance.scan_text(h, is_html=True) and "None" not in h and "nan" not in h.lower().split()
    for i, _ in crypto.SECTIONS:
        assert f'id="{i}"' in h
    assert not any(x in h for x in ("binance.com", "coinbase.com", "okx.com", "bybit"))                             # không dẫn liên kết tới sàn
    assert json.loads(it["store"]) == pack


def test_check_rejects_bad_series(cfg, pack):
    for v in ([1.0] * 100, [1.0] * 500 + [9.0], [1.0] * 500 + [0.0]):
        assert crypto.check({**pack, "series": {**pack["series"], "BTC": v}}, cfg)
    assert crypto.check(None, cfg) and crypto.check({**pack, "series": {"BTC": pack["series"]["BTC"]}}, cfg)


def test_fetch_command_falls_back_to_live_copy(cfg, pack, tmp_path, monkeypatch):
    out = tmp_path / "c.json"
    args = argparse.Namespace(root=str(ROOT), out=str(out), budget=5, base_url="https://x.example/")
    monkeypatch.setattr(crypto, "collect", lambda c, f: ({"asof": "2026-12-25", "series": {}, "caps": {}, "global": None}, ["lỗi"]))
    monkeypatch.setattr(crypto, "previous", lambda f, u: pack)
    assert cli.cmd_crypto_fetch(args) == 4 and json.loads(out.read_text(encoding="utf-8"))["asof"] == pack["asof"]
    monkeypatch.setattr(crypto, "previous", lambda f, u: None)
    assert cli.cmd_crypto_fetch(args) == 3
