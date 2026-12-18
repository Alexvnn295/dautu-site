"""Pipeline: thu thập (mạng giả) → kiểm tra → phân tích → gói JSON. Không chạm mạng thật."""
import json
import math

import numpy as np
import pandas as pd
import pytest
import requests

from dautu import demo, pipeline, validate
from dautu.analytics import core as c
from dautu.model import Dataset
from dautu.sources import macro as src_macro

TODAY = "2026-12-10"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(src_macro, "now_vn_date", lambda: TODAY)


# ---------------------------------------------------------------- hàm nhỏ
def test_weekly_keeps_last_observation_of_each_week():
    days = pd.bdate_range("2026-11-02", "2026-11-20")                     # 3 tuần trọn
    s = pd.Series(np.arange(len(days), dtype=float), index=days).drop(pd.Timestamp("2026-11-13"))   # thứ Sáu tuần 2 nghỉ
    w = pipeline._weekly(s)
    assert list(w.index.strftime("%Y-%m-%d")) == ["2026-11-06", "2026-11-12", "2026-11-20"]


def test_pack_encodes_days_since_epoch():
    s = pd.Series([10.123, 11.5], index=pd.to_datetime(["1970-01-02", "2026-12-10"]))
    assert pipeline._pack(s) == {"t": [1, 20797], "v": [10.12, 11.5]}
    assert pipeline._pack(s, 0) == {"t": [1, 20797], "v": [10, 12]}
    assert all(isinstance(v, int) for v in pipeline._pack(s, 0)["v"])


def test_pack_split_weekly_far_part_and_daily_tail():
    days = pd.bdate_range("2020-01-01", "2026-12-10")
    s = pd.Series(np.linspace(100, 200, len(days)), index=days)
    out = pipeline._pack_split(s, 250)
    assert len(out["d"]["t"]) == 250 and out["d"]["v"][-1] == 200.0
    assert out["w"]["t"][-1] < out["d"]["t"][0]                           # hai phần không chồng nhau
    t_all = out["w"]["t"] + out["d"]["t"]
    assert t_all == sorted(t_all) and len(set(t_all)) == len(t_all)
    assert len(out["w"]["t"]) < (len(days) - 250) / 4                      # phần xa nhẹ hơn ~5 lần
    short = pipeline._pack_split(s.iloc[:100], 250)
    assert short["w"] == {"t": [], "v": []} and len(short["d"]["t"]) == 100


def test_fix_scale_converts_thousand_dong_only():
    df = pd.DataFrame({"date": pd.bdate_range("2026-12-01", periods=3), "open": [25.0, 25.5, 26.0], "high": [26.0, 26.0, 26.5],
                       "low": [24.5, 25.0, 25.5], "close": [25.5, 25.8, 26.2], "volume": [100.0, 200.0, 300.0]})
    out = pipeline._fix_scale(df)
    assert list(out["close"]) == [25500.0, 25800.0, 26200.0] and list(out["volume"]) == [100.0, 200.0, 300.0]
    assert list(df["close"]) == [25.5, 25.8, 26.2]                        # không sửa bảng gốc
    assert pipeline._fix_scale(out) is out                                # đã là đồng thì giữ nguyên


def test_risk_free_priority(cfg):
    real = Dataset(mode="real", asof=TODAY, deposit_rates={2024: 4.8})
    rf, note = pipeline.risk_free(real, cfg)
    assert rf == pytest.approx(cfg["reference"]["deposit_now"]["rate_12m"] / 100) and cfg["reference"]["deposit_now"]["label"] in note
    rf, note = pipeline.risk_free(Dataset(mode="demo", asof=TODAY, deposit_rates={2023: 5.0, 2025: 6.4}), cfg)
    assert rf == pytest.approx(0.064) and "2025" in note
    rf, note = pipeline.risk_free(Dataset(mode="demo", asof=TODAY), cfg)
    assert rf == cfg["analysis"]["risk_free_fallback"] and "Giả định" in note


# ---------------------------------------------------------------- phân tích bộ dữ liệu mẫu
def test_demo_packs_are_complete_and_publishable(packs):
    assert set(packs) == {"stocks.json", "series_stocks.json", "funds.json", "series_funds.json", "channels.json",
                          "market.json", "series_indices.json", "reference.json", "meta.json"}
    assert packs["meta.json"]["counts"] == {"indices": 4, "stocks": 40, "funds": 24, "channels": 7}
    assert pipeline.is_publishable(packs) == (True, "ok")
    assert validate.check_packs(packs) == []
    json.dumps(packs, allow_nan=False)                                    # không NaN/Infinity, không kiểu lạ


def test_demo_dataset_passes_validation(demo_ds):
    issues = validate.check_dataset(demo_ds)
    assert [i for i in issues if i.level == "error"] == []
    assert issues == []                                                   # dữ liệu mẫu sạch: không cảnh báo nào


def test_market_pack_matches_source_series(demo_ds, packs):
    row = packs["market.json"]["indices"][0]
    s = demo_ds.indices["VNINDEX"]["close"]
    assert row["key"] == "VNINDEX" and row["name"] == "VN-Index"
    assert row["last"] == pytest.approx(float(s.iloc[-1]), abs=1e-6)
    assert row["chg_1d"] == pytest.approx(float(s.iloc[-1] / s.iloc[-2] - 1), abs=1e-6)
    assert row["pts_1d"] == pytest.approx(float(s.iloc[-1] - s.iloc[-2]), abs=1e-6)
    assert row["lo_52w"] <= row["last"] <= row["hi_52w"]
    assert [r["key"] for r in packs["market.json"]["indices"]] == ["VNINDEX", "VN30", "HNX", "UPCOM"]
    b = packs["market.json"]["breadth"]
    assert b["n"] == 40 and b["up"] + b["down"] + b["flat"] == 40
    spot = packs["market.json"]["spot"]
    assert spot["gold"]["sell"] > spot["gold"]["buy"] > 0 and spot["usd"]["sell"] > 20_000 and spot["deposit"]["rate_12m"] > 0


def test_series_packs_line_up_with_tables(demo_ds, packs):
    for r in packs["stocks.json"]["rows"]:
        ser = packs["series_stocks.json"][r["symbol"]]
        assert ser["d"]["v"][-1] == round(r["price"]) and ser["d"]["t"][-1] == (pd.Timestamp(r["date"]) - pipeline.EPOCH).days
    for r in packs["funds.json"]["rows"]:
        ser = packs["series_funds.json"][str(r["id"])]
        assert ser["v"][-1] == pytest.approx(r["nav"], abs=0.01) and len(ser["t"]) == len(ser["v"]) > 10
    assert set(packs["funds.json"]["details"]) == {str(r["id"]) for r in packs["funds.json"]["rows"]}
    assert packs["funds.json"]["counts"] == {"STOCK": 10, "BOND": 8, "BALANCED": 6}


def test_channel_pack_from_demo(packs):
    ch = packs["channels.json"]
    keys = [x["key"] for x in ch["channels"]]
    assert keys == ["vnindex", "fund_stock", "fund_bond", "gold", "deposit", "usd", "btc"]
    by = {x["key"]: x for x in ch["channels"]}
    assert by["deposit"]["mdd"] == 0 and by["deposit"]["vol"] < 0.02       # tiền gửi không sụt giảm
    assert by["fund_bond"]["vol"] < by["fund_stock"]["vol"] < by["btc"]["vol"]
    assert by["fund_stock"]["worst_year"] > -0.6                           # hồi quy lỗi xáo tháng: từng ra −35% giả trong một năm thị trường tăng
    lv = ch["levels"]["fund_stock"]
    steps = [b / a - 1 for a, b in zip(lv, lv[1:]) if a and b]
    assert min(steps) > -0.25 and max(steps) < 0.25                        # bình quân nhóm quỹ không thể nhảy 40% một tháng
    assert ch["ytd_year"] == 2026 and ch["last_day"] == TODAY and ch["rf"] > 0
    assert all(by[k]["last"] == TODAY for k in keys)
    assert len(ch["corr"]["matrix"]) == 7


def test_fund_index_tracks_market_in_demo(packs):
    """Quỹ cổ phiếu mẫu có beta ≈ 0,85 với thị trường → tương quan tháng phải cao (kiểm tra thứ tự thời gian đúng)."""
    corr = packs["channels.json"]["corr"]
    i, j = corr["keys"].index("vnindex"), corr["keys"].index("fund_stock")
    assert corr["matrix"][i][j] > 0.9


# ---------------------------------------------------------------- bộ dữ liệu rỗng / thiếu
def test_empty_dataset_analyses_without_crashing_but_is_not_publishable(cfg):
    packs = pipeline.analyze(Dataset(mode="real", asof=TODAY), cfg)
    assert packs["meta.json"]["counts"] == {"indices": 0, "stocks": 0, "funds": 0, "channels": 0}
    assert packs["stocks.json"]["rows"] == [] and packs["channels.json"]["channels"] == [] and packs["market.json"]["breadth"] == {"n": 0}
    ok, why = pipeline.is_publishable(packs)
    assert ok is False and "cốt lõi" in why
    assert validate.check_packs(packs) == []                              # cấu trúc vẫn đúng, chỉ là trống
    json.dumps(packs, allow_nan=False)


def test_funds_only_dataset_is_publishable(demo_ds, cfg):
    ds = Dataset(mode="real", asof=TODAY, funds=demo_ds.funds, navs=demo_ds.navs, fund_details=demo_ds.fund_details)
    packs = pipeline.analyze(ds, cfg)
    assert packs["meta.json"]["counts"]["funds"] == 24 and packs["meta.json"]["counts"]["stocks"] == 0
    assert [x["key"] for x in packs["channels.json"]["channels"]] == ["fund_stock", "fund_bond"]
    assert pipeline.is_publishable(packs)[0] is True


def test_is_publishable_rejects_non_finite_numbers(packs):
    broken = {**packs, "market.json": {**packs["market.json"], "spot": {"usd": {"sell": float("nan")}}}}
    ok, why = pipeline.is_publishable(broken)
    assert ok is False and "market.json" in why and "/spot/usd/sell" in why
    assert pipeline._find_nonfinite({"a": [1, {"b": math.inf}]}) == "/a[1]/b"
    assert pipeline._find_nonfinite({"a": [1, 2.5, "x", None]}) is None


# ---------------------------------------------------------------- thu thập với mạng giả
def epoch_vn(day: pd.Timestamp) -> int:
    return int((day - pd.Timedelta(hours=7)).tz_localize("UTC").timestamp())


def vci_item(symbol: str, df: pd.DataFrame, tail: int, scale: float = 1.0) -> dict:
    d = df.iloc[-tail:]
    return {"symbol": symbol, "t": [epoch_vn(x) for x in d["date"]], "o": (d["open"] / scale).round(4).tolist(),
            "h": (d["high"] / scale).round(4).tolist(), "l": (d["low"] / scale).round(4).tolist(),
            "c": (d["close"] / scale).round(4).tolist(), "v": d["volume"].tolist()}


def yahoo_payload(s: pd.Series) -> dict:
    return {"chart": {"result": [{"timestamp": [int(x.timestamp()) for x in s.index],
                                  "indicators": {"quote": [{"close": [float(v) for v in s]}]}}]}}


@pytest.fixture(scope="module")
def world():
    """Thế giới giả: các "máy chủ" trả dữ liệu dựng từ bộ mẫu, theo đúng định dạng từng nguồn."""
    ds = demo.build()
    vci_names = {"VNINDEX": "VNINDEX", "VN30": "VN30", "HNXIndex": "HNX", "HNXUpcomIndex": "UPCOM"}

    def gap_chart(url, kw):
        out = []
        for sym in kw["json_body"]["symbols"]:
            if sym in vci_names:
                out.append(vci_item(sym, ds.indices[vci_names[sym]], kw["json_body"]["countBack"]))
            elif sym in ds.prices:
                out.append(vci_item(sym, ds.prices[sym], kw["json_body"]["countBack"]))
        return out

    def entrade(url, kw):
        sym, is_index = kw["params"]["symbol"], "/index" in url
        df = ds.indices[sym] if is_index else ds.prices[sym]
        item = vci_item(sym, df, 2000, 1.0 if is_index else 1000.0)        # Entrade: cổ phiếu tính bằng nghìn đồng
        return {k: item[k] for k in "tohlcv"}

    def nav_history(url, kw):
        s = ds.navs[kw["json_body"]["productId"]]
        return {"data": [{"navDate": d.strftime("%Y-%m-%d"), "nav": float(v)} for d, v in s.items()]}

    def detail(url, kw):
        det = ds.fund_details[int(url.rsplit("/", 1)[1])]
        return {"data": {"productTopHoldingList": [{"stockCode": h["code"], "netAssetPercent": h["pct"], "industry": h["industry"]} for h in det["top"]],
                         "productAssetHoldingList": [{"assetType": {"name": a["name"]}, "assetPercent": a["pct"]} for a in det["assets"]]}}

    fund_rows = [{"id": int(r["id"]), "shortName": r["code"], "name": r["name"], "dataFundAssetType": {"code": r["type"]},
                  "owner": {"shortName": r["manager"]}, "managementFee": r["mgmt_fee"], "nav": r["nav"]} for r in ds.funds.to_dict("records")]
    symbols = [{"symbol": r["symbol"], "companyName": r["name"], "exchange": "HSX" if r["exchange"] == "HOSE" else r["exchange"],
                "sector": r["sector"], "icbCode": "1", "vn30": i < 30} for i, r in enumerate(ds.listing.to_dict("records"))]
    xau = ds.gold_hist / ds.usd_hist / (37.5 / 31.1034768)
    btc_rows = [[int(d.timestamp() * 1000), "0", "0", "0", str(float(v)), "0"] for d, v in ds.btc_usd.iloc[-900:].items()]
    routes = {
        "gap-chart": gap_chart, "getAll": {"data": [{"symbol": r["symbol"], "organName": r["name"], "board": "HSX"} for r in ds.listing.to_dict("records")]},
        "getByGroup": {"data": [{"symbol": s} for s in ds.prices]},
        "statistics-financial": lambda url, kw: {"data": [{"year": 2026, "quarter": 3, "pe": 12.5, "pb": 1.9, "marketCap": 5e12}]},
        "symbols.json": symbols,
        "ratios.json": {"generatedAt": "2026-12-05", "ratios": [{"symbol": s, "period": "2026Q3", "roe": 0.15, "roa": 0.05, "shares": 1e8} for s in ds.prices]},
        "/ohlcs/": entrade,
        "products/filter": {"data": {"rows": fund_rows}}, "get-nav-history": nav_history, "/res/products/": detail,
        "vietcombank": {"Data": [{"currencyCode": "USD", "cash": "26,010", "transfer": "26,040", "sell": "26,400"}]},
        "chart/VND=X": yahoo_payload(ds.usd_hist), "chart/GC=F": yahoo_payload(xau),
        "btmc": {"DataList": {"Data": [{"@n_1": "VÀNG MIẾNG SJC", "@pb_1": "10400000", "@ps_1": "10650000", "@d_1": "10/12/2026"}]}},
        "giavang": {"data": [{"type_code": "SJL1L10", "buy": 10390, "sell": 10640}]},
        "FR.INR.DPST": [{}, [{"date": str(y), "value": v} for y, v in ds.deposit_rates.items() if y <= 2024]],
        "FP.CPI.TOTL.ZG": [{}, [{"date": str(y), "value": v} for y, v in ds.cpi.items() if y <= 2025]],
        "klines": btc_rows,
        "locationforecast": {"properties": {"timeseries": [
            {"time": f"2026-12-10T{h:02d}:00:00Z", "data": {"instant": {"details": {"air_temperature": 26.0 + h % 5}},
             "next_1_hours": {"summary": {"symbol_code": "clearsky_day"}, "details": {"precipitation_amount": 0.0}}}}
            for h in range(0, 17)]}},
    }
    return ds, routes


def test_collect_real_happy_path_end_to_end(world, cfg, route_fetcher):
    demo_ds, routes = world
    f = route_fetcher(dict(routes))
    ds = pipeline.collect_real(cfg, f)
    assert ds.mode == "real" and ds.asof == TODAY and ds.notes == []
    assert set(ds.indices) == {"VNINDEX", "VN30", "HNX", "UPCOM"} and len(ds.prices) == 40
    assert len(ds.funds) == 24 and len(ds.navs) == 24 and len(ds.fund_details) == 24
    assert ds.sources["indices"] == "Vietcap" and ds.sources["stocks"] == "Vietcap" and ds.sources["funds"] == "Fmarket"
    assert ds.gold_spot["source"] == "Bảo Tín Minh Châu" and ds.gold_spot["sell"] == 106_500_000
    assert ds.fx_spot["USD"]["sell"] == 26400.0 and ds.gold_kind == "world" and len(ds.gold_hist) > 3000
    assert ds.gold_hist.iloc[-1] == pytest.approx(float(demo_ds.gold_hist.iloc[-1]), rel=1e-6)   # USD/oz × tỷ giá × oz/lượng khớp lại
    assert max(ds.deposit_rates) == 2024 and max(ds.cpi) == 2025 and len(ds.btc_usd) == 900
    r = ds.ratios["M01"]
    assert r["pe"] == 12.5 and r["roe"] == 0.15 and r["market_cap"] == 5e12 and r["period"] == "2026Q3"   # hai nguồn gộp lại
    assert list(ds.listing["exchange"].unique()) and set(ds.listing["exchange"]) <= {"HOSE", "HNX"}
    assert ds.health["vci_ohlc"]["ok"] == ds.health["vci_ohlc"]["calls"] == 5                     # 1 lượt chỉ số + 4 lượt × 10 mã
    assert ds.gold_sjc_log.iloc[-1] == 106_500_000
    assert ds.climate["cities"]["hcm"]["days"][0] == {"date": "2026-12-10", "kind": "nang", "tmax": 30.0, "tmin": 26.0,
                                                      "rain_mm": 0.0}

    issues = validate.check_dataset(ds)
    assert [i for i in issues if i.level == "error"] == []
    packs = pipeline.analyze(ds, cfg)
    assert pipeline.is_publishable(packs) == (True, "ok") and validate.check_packs(packs) == []
    assert set(packs["meta.json"]["climate"]["cities"]) == {"hcm", "hn"}
    assert packs["meta.json"]["counts"] == {"indices": 4, "stocks": 40, "funds": 24, "channels": 7}
    ch = {x["key"]: x for x in packs["channels.json"]["channels"]}
    assert ch["gold"]["name"] == "Vàng (giá thế giới quy đổi)" and "chưa gồm chênh lệch" in ch["gold"]["note"]
    assert packs["channels.json"]["sources"]["vnindex"] == "Vietcap"
    assert packs["meta.json"]["rf"] == pytest.approx(cfg["reference"]["deposit_now"]["rate_12m"] / 100)
    # Giá lấy qua mạng giả phải ra đúng con số của bộ mẫu gốc
    m01 = [r for r in packs["stocks.json"]["rows"] if r["symbol"] == "M01"][0]
    assert m01["price"] == float(demo_ds.prices["M01"]["close"].iloc[-1]) and m01["exchange"] == "HOSE"
    assert m01["mcap"] == pytest.approx(5000.0)


def test_collect_real_survives_total_outage(cfg, route_fetcher):
    ds = pipeline.collect_real(cfg, route_fetcher({}))
    assert ds.indices == {} and ds.prices == {} and len(ds.funds) == 0 and ds.gold_spot is None
    assert len(ds.notes) >= 8 and any("Vietcap" in n for n in ds.notes) and any("Fmarket" in n for n in ds.notes)
    assert all(h["ok"] == 0 for h in ds.health.values())
    packs = pipeline.analyze(ds, cfg)
    assert pipeline.is_publishable(packs)[0] is False                     # → giữ nguyên bản đang chạy
    assert [i.msg for i in validate.check_dataset(ds)] == ["không lấy được chỉ số nào"]


def test_collect_real_falls_back_when_vietcap_is_down(world, cfg, route_fetcher):
    _, routes = world
    routes = {k: v for k, v in routes.items() if k not in ("gap-chart", "getAll", "getByGroup", "statistics-financial", "btmc")}
    ds = pipeline.collect_real(cfg, route_fetcher(routes))
    assert ds.sources["indices"] == "DNSE Entrade" and set(ds.indices) == {"VNINDEX", "VN30", "HNX", "UPCOM"}
    assert ds.sources["stocks"] == "DNSE Entrade" and len(ds.prices) == 30          # rổ dự phòng VN30 từ danh mục GitHub
    assert any("tạm dùng rổ VN30" in n for n in ds.notes)
    assert float(ds.prices["M01"]["close"].median()) > 1000                         # nghìn đồng đã đổi ra đồng
    assert ds.gold_spot["source"] == "GiaVang.net" and ds.gold_spot["sell"] == 106_400_000
    assert "pe" not in ds.ratios["M01"] and ds.ratios["M01"]["roe"] == 0.15         # chỉ còn bộ GitHub: không có P/E
    packs = pipeline.analyze(ds, cfg)
    assert pipeline.is_publishable(packs)[0] is True
    row = [r for r in packs["stocks.json"]["rows"] if r["symbol"] == "M01"][0]
    assert row["pe"] is None and row["mcap"] == pytest.approx(row["price"] * 1e8 / 1e9)


def finfo_routes(ds) -> dict:
    """VNDirect FInfo giả: cổ phiếu trả giá điều chỉnh bằng nghìn đồng, chỉ số trả điểm; lọc theo ``date:gte``."""
    def rows_for(df, code, start, stock):
        d = df[df["date"] >= start]
        out = []
        for day, o, h, l, c, v in zip(d["date"], d["open"], d["high"], d["low"], d["close"], d["volume"]):
            row = {"code": code, "date": day.strftime("%Y-%m-%d"), "nmVolume": v}
            if stock:      # giá điều chỉnh bằng nghìn đồng; giá gốc cố ý lệch 1,5 lần để lộ ra nếu bộ đọc dùng nhầm
                row.update(adOpen=o / 1000, adHigh=h / 1000, adLow=l / 1000, adClose=c / 1000, close=c / 1000 * 1.5)
            else:
                row.update(open=o, high=h, low=l, close=c)
            out.append(row)
        return out

    def answer(stock):
        def handler(url, kw):
            code, start = kw["params"]["q"].replace("code:", "").split("~date:gte:")
            df = ds.prices[code] if stock else ds.indices[code]
            return {"data": rows_for(df, code, pd.Timestamp(start), stock), "totalPages": 1}
        return handler

    return {"/v4/stock_prices": answer(True), "/v4/vnmarket_prices": answer(False)}


def test_collect_real_uses_vndirect_finfo_as_last_resort(world, cfg, route_fetcher):
    demo_ds, routes = world
    routes = {k: v for k, v in routes.items() if k not in ("gap-chart", "getAll", "getByGroup", "statistics-financial", "/ohlcs/")}
    f = route_fetcher({**routes, **finfo_routes(demo_ds)})
    ds = pipeline.collect_real(cfg, f)
    assert ds.sources["indices"] == "VNDirect" and set(ds.indices) == {"VNINDEX", "VN30", "HNX", "UPCOM"}
    assert ds.sources["stocks"] == "VNDirect" and len(ds.prices) == 30
    # Đúng thứ tự dự phòng: Entrade → VNDirect dchart → VNDirect FInfo cho chỉ số; Entrade → FInfo cho cổ phiếu
    assert sum("/ohlcs/index" in u for u in f.seen) == 4 and sum("dchart" in u for u in f.seen) == 4
    assert sum("vnmarket_prices" in u for u in f.seen) == 4
    assert sum("/ohlcs/stock" in u for u in f.seen) == 30 and sum("/v4/stock_prices" in u for u in f.seen) == 30
    # Giá điều chỉnh (nghìn đồng) đổi ra đồng khớp bộ mẫu; trường ``close`` chưa điều chỉnh (cố ý lệch 1,5 lần) không được dùng
    got, want = ds.prices["M01"], demo_ds.prices["M01"]
    tail = want[want["date"] >= got["date"].iloc[0]].reset_index(drop=True)
    assert len(got) == len(tail) > 1000 and got["close"].to_numpy() == pytest.approx(tail["close"].to_numpy(), rel=1e-9)
    assert ds.indices["VNINDEX"]["close"].iloc[-1] == pytest.approx(float(demo_ds.indices["VNINDEX"]["close"].iloc[-1]))
    assert len(ds.indices["VNINDEX"]) == len(demo_ds.indices["VNINDEX"])           # đủ lịch sử dài cho so sánh kênh
    packs = pipeline.analyze(ds, cfg)
    assert pipeline.is_publishable(packs) == (True, "ok") and validate.check_packs(packs) == []
    assert packs["channels.json"]["sources"]["vnindex"] == "VNDirect"
    assert [i for i in validate.check_dataset(ds) if i.level == "error"] == []


def test_collect_real_empty_ratio_bodies_are_noted_and_stop_early(world, cfg, route_fetcher):
    _, routes = world
    routes = dict(routes)
    routes["statistics-financial"] = {}                                             # Vietcap trả thân rỗng kèm mã 200
    f = route_fetcher(routes)
    ds = pipeline.collect_real(cfg, f)
    assert sum("statistics-financial" in u for u in f.seen) == 5
    assert sum("phản hồi rỗng" in n for n in ds.notes) == 5 and "pe" not in ds.ratios["M01"]


def test_collect_real_stops_calling_ratios_after_five_failures(world, cfg, route_fetcher):
    _, routes = world
    routes = dict(routes)
    routes["statistics-financial"] = requests.ConnectionError("chặn")
    f = route_fetcher(routes)
    pipeline.collect_real(cfg, f)
    assert sum("statistics-financial" in u for u in f.seen) == 5


def test_merge_store_accumulates_sjc_and_switches_when_long_enough(tmp_path):
    days = pd.bdate_range(end="2026-12-09", periods=760)
    pd.DataFrame({"date": days.strftime("%Y-%m-%d"), "sell": np.linspace(80e6, 105e6, len(days))}).to_csv(tmp_path / "gold_sjc.csv", index=False)
    ds = Dataset(mode="real", asof=TODAY, gold_spot={"name": "SJC", "buy": 104e6, "sell": 106.5e6})
    pipeline._merge_store(ds, tmp_path)
    assert len(ds.gold_sjc_log) == 761 and ds.gold_sjc_log.index[-1] == pd.Timestamp(TODAY) and ds.gold_sjc_log.iloc[-1] == 106.5e6
    assert ds.gold_kind == "sjc" and len(ds.gold_hist) == 761             # đủ 3 năm → dùng giá trong nước
    frame = pipeline.gold_store_frame(ds)
    assert list(frame.columns) == ["date", "sell"] and frame.iloc[-1].to_dict() == {"date": TODAY, "sell": 106_500_000.0}

    young = Dataset(mode="real", asof=TODAY, gold_spot={"name": "SJC", "buy": 1, "sell": 106.5e6}, gold_kind="world")
    pipeline._merge_store(young, None)
    assert len(young.gold_sjc_log) == 1 and young.gold_kind == "world"     # chưa đủ dài: vẫn dùng vàng thế giới quy đổi
    nothing = Dataset(mode="real", asof=TODAY)
    pipeline._merge_store(nothing, tmp_path / "không-có")
    assert nothing.gold_sjc_log.empty and pipeline.gold_store_frame(nothing) is None


def test_same_day_rerun_overwrites_todays_store_row(tmp_path):
    (tmp_path / "gold_sjc.csv").write_text(f"date,sell\n2026-12-09,105000000\n{TODAY},106000000\n")
    ds = Dataset(mode="real", asof=TODAY, gold_spot={"name": "SJC", "buy": 1, "sell": 106_500_000})
    pipeline._merge_store(ds, tmp_path)
    assert list(ds.gold_sjc_log) == [105_000_000.0, 106_500_000.0]
