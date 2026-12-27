"""Gói số cho trang chủ: tiêu đề phải khớp số, thiếu dữ liệu thì bỏ khối."""
import datetime as dt


from dautu import channels, home, pipeline, realty


def ref(key, ytd, page="chung-khoan", asof="2026-12-25"):
    return {"key": key, "name": key, "page": page, "ytd": ytd, "asof": asof, "note": None}


def test_ytd_is_sorted_and_the_sentence_matches():
    y = home._ytd([ref("vnindex", -0.1), ref("btc", -0.4, "crypto"), ref("quy-tp", 0.06), ref("sjc", 0.02, "vang"), ref("eth", 0.9, "crypto"), ref("hanoi", None)])
    assert [r["key"] for r in y["rows"]] == ["quy-tp", "sjc", "vnindex", "btc"]                    # bỏ ETH và dòng chưa có số
    assert y["text"] == "Từ đầu năm, 2 trong 4 thước đo tăng. Cao nhất là quỹ trái phiếu (+6,0%), thấp nhất là Bitcoin (−40,0%)."
    assert {r["key"]: r["route"] for r in y["rows"]}["sjc"] == "so-sanh-kenh"                        # vàng chưa có trang riêng
    assert home._ytd([ref("vnindex", 0.1)]) is None


def test_foreign_groups_by_month():
    hist = [{"date": f"2026-{m:02}-{d:02}", "foreign": -100.0 if m < 7 else 30.0} for m in range(1, 9) for d in (5, 6)]
    f = home._foreign(hist)
    assert f["title"] == "Khối ngoại bán ròng 6 trong 8 tháng gần nhất" and f["rows"][0] == {"m": "2026-01", "v": -200}
    assert "bán ròng 1.080 tỷ" in f["text"] and "tháng 1/2026: bán ròng 200 tỷ" in f["text"]
    assert home._foreign(hist[:4]) is None


def test_stock_block_skips_thin_and_stale_rows():
    rows = [{"symbol": f"S{i:02}", "sector": f"N{i % 5}", "chg_1d": (i - 20) / 1000, "price": 1e4, "adv_20": 9, "date": "2026-12-25"} for i in range(40)]
    rows += [{"symbol": "MONG", "sector": "N0", "chg_1d": 0.14, "price": 1e4, "adv_20": 0.2, "date": "2026-12-25"}, {"symbol": "CU", "sector": "N0", "chg_1d": 0.2, "price": 1e4, "adv_20": 9, "date": "2026-12-20"}]
    s = home._stocks({"asof": "2026-12-25", "rows": rows})
    assert [r["symbol"] for r in s["up"]] == ["S39", "S38", "S37", "S36", "S35"] and s["down"][0]["symbol"] == "S00" and s["n"] == 41
    assert s["sec_title"] == f"{sum(x['chg'] > 0 for x in s['sectors'])} trong 5 nhóm ngành tăng"


def test_rates_and_realty_from_config():
    d, r = channels.load(pipeline.ROOT), realty.load(pipeline.ROOT)
    x = home._rates(d)
    assert sum(b["n"] for b in x["bins"]) == x["n"] == len(d["rates"]["rows"])
    y = home._realty(r)
    assert y["deals"][-1]["v"] == r["deals"][-1]["value"] and len(y["prices"]) == 4
    r2 = {**r, "deals": [{"period": "Quý I/2027", "value": 100}, {"period": "Quý II/2027", "value": 120}]}
    assert home._realty(r2)["title"] == "120 giao dịch nhà đất trong quý"


def test_empty_blocks_are_left_out():
    assert home.build({"meta.json": {"hidden": ["stocks", "funds"]}}) == {}
    day = dt.date(2026, 1, 1)
    hist = [{"date": (day + dt.timedelta(days=i)).isoformat(), "vnindex": 1000 + i, "foreign": 1.0} for i in range(200)]
    out = home.build({"meta.json": {"hidden": ["stocks", "funds"]}}, hist=hist)
    assert set(out) == {"vnindex", "foreign"} and len(out["vnindex"]["t"]) == 200
    assert out["foreign"]["title"].startswith("Khối ngoại mua ròng")
