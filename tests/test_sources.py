"""Bộ đọc phản hồi của từng nguồn dữ liệu.

- ``symbols_sample.json`` và ``ratios_sample.json`` là trích đoạn THẬT từ bộ dữ liệu công khai vnstock-js (tải 10/12/2026).
- Các phản hồi còn lại dựng theo đúng cấu trúc mà các dự án mã nguồn mở tham khảo đang đọc; chúng kiểm tra
  logic đọc và chuẩn hoá, còn việc điểm cuối có trả đúng cấu trúc đó hay không do ``tools/probe.py`` kiểm tra trên mạng thật.
"""
import pandas as pd
import pytest
import requests

from helpers import load_fixture
from dautu.http import FetchError
from dautu.sources import funds, macro, market

# 00:00 giờ Việt Nam = 17:00 UTC hôm trước
T_2026_12_08 = int(pd.Timestamp("2026-12-07T17:00:00Z").timestamp())
T_2026_12_09 = T_2026_12_08 + 86400
T_2026_12_10 = T_2026_12_09 + 86400


# ---------------------------------------------------------------- dữ liệu thật trên GitHub
def test_symbols_json_real_sample_keeps_listed_stocks_and_maps_hsx_to_hose():
    df = market.parse_symbols_json(load_fixture("symbols_sample.json"))
    got = df.set_index("symbol")
    assert set(got.index) == {"FPT", "VCB", "HPG", "SHS", "ACV"}      # bỏ chứng quyền, phái sinh, huỷ niêm yết, trái phiếu
    assert got.loc["FPT", "exchange"] == "HOSE" and got.loc["SHS", "exchange"] == "HNX" and got.loc["ACV", "exchange"] == "UPCOM"
    assert bool(got.loc["FPT", "vn30"]) and not bool(got.loc["SHS", "vn30"])
    assert got.loc["FPT", "sector"] == "Công nghệ Thông tin" and got.loc["VCB", "sector"] == "Ngân hàng"
    assert got.loc["FPT", "name"] == "Công ty Cổ phần FPT"


def test_symbols_json_tolerates_garbage():
    assert market.parse_symbols_json(None).empty
    assert market.parse_symbols_json(["x", {"symbol": "AB"}, {"exchange": "HSX"}]).empty
    assert list(market.parse_symbols_json([]).columns) == ["symbol", "name", "exchange", "sector", "icb", "vn30"]


def test_ratios_json_real_sample():
    generated, ratios = market.parse_ratios_json(load_fixture("ratios_sample.json"))
    assert generated == "2026-12-05"
    assert set(ratios) == {"A32", "AAA", "FPT", "HPG", "VCB"}
    fpt = ratios["FPT"]
    assert fpt["period"] == "2026Q3" and fpt["shares"] == 1885727648
    assert fpt["roe"] == pytest.approx(0.2601821724) and fpt["gross_margin"] == pytest.approx(0.3292427114)
    assert "pe" not in fpt and "pb" not in fpt                         # bộ này không có P/E, P/B
    assert market.parse_ratios_json([]) == ("", {}) and market.parse_ratios_json(None) == ("", {})


# ---------------------------------------------------------------- Vietcap
def vci_item(symbol="FPT"):
    return {"symbol": symbol, "t": [T_2026_12_09, T_2026_12_08, T_2026_12_10, T_2026_12_10, T_2026_12_10 + 86400],
            "o": [101, 100, 102, 102.5, 0], "h": [103, 101, 104, 104.5, 0], "l": [100, 99, 101, 101.5, 0],
            "c": [102, 100.5, 103, 103.5, 0], "v": [2000, 1000, 3000, 3500, 0]}


def test_vci_ohlc_normalises_dates_order_duplicates_and_bad_rows():
    out = market.parse_vci_ohlc([vci_item()])
    df = out["FPT"]
    assert list(df.columns) == market.COLS
    assert list(df["date"].dt.strftime("%Y-%m-%d")) == ["2026-12-08", "2026-12-09", "2026-12-10"]   # giờ VN, tăng dần
    assert list(df["close"]) == [100.5, 102.0, 103.5]            # ngày trùng giữ bản cuối; giá 0 bị loại
    assert df["volume"].iloc[-1] == 3500


def test_vci_ohlc_accepts_wrapped_payload_and_skips_malformed_items():
    out = market.parse_vci_ohlc({"data": [vci_item("vcb"), {"symbol": "XXX"}, "rác", {"symbol": "YYY", "c": "không phải mảng"}]})
    assert list(out) == ["VCB"]
    assert market.parse_vci_ohlc(None) == {} and market.parse_vci_ohlc({"message": "blocked"}) == {}


def test_vci_ohlc_truncates_unequal_arrays():
    item = vci_item()
    item["v"] = item["v"][:2]
    assert len(market.parse_vci_ohlc([item])["FPT"]) == 2


def test_fetch_vci_ohlc_translates_index_names_both_ways(route_fetcher):
    seen = {}

    def answer(url, kw):
        seen.update(kw["json_body"])
        return [vci_item("HNXIndex"), vci_item("VNINDEX"), {"symbol": "HNXUpcomIndex", "t": [], "o": [], "h": [], "l": [], "c": [], "v": []}]

    got = market.fetch_vci_ohlc(route_fetcher({"gap-chart": answer}), ["VNINDEX", "HNX", "UPCOM"], 500)
    assert seen["symbols"] == ["VNINDEX", "HNXIndex", "HNXUpcomIndex"] and seen["timeFrame"] == "ONE_DAY" and seen["countBack"] == 500
    assert set(got) == {"VNINDEX", "HNX"}                         # tên được đổi lại; chuỗi rỗng bị bỏ


def test_vci_listing_and_group():
    df = market.parse_vci_listing({"data": [
        {"symbol": "fpt", "organName": "FPT", "board": "HSX", "type": "stock"},
        {"symbol": "SHS", "organShortName": "SHS", "exchange": "hnx", "type": "STOCK"}, {"organName": "thiếu mã"}]})
    assert df.to_dict("records") == [{"symbol": "FPT", "name": "FPT", "exchange": "HOSE", "type": "STOCK"},
                                     {"symbol": "SHS", "name": "SHS", "exchange": "HNX", "type": "STOCK"}]
    assert market.parse_symbols(["vcb", "FPT", "fpt", {"symbol": "hpg"}, None, ""]) == ["FPT", "HPG", "VCB"]
    assert market.parse_symbols({"data": [{"symbol": "ACB"}]}) == ["ACB"]


def test_vci_ratios_takes_latest_period_with_tolerant_keys():
    payload = {"data": [
        {"year": 2025, "quarter": 4, "pe": 30.0, "pb": 5.0},
        {"yearReport": 2026, "lengthReport": 3, "PE": 21.5, "priceToBook": 4.2, "ROE": 0.26, "marketCap": 2.1e14,
         "epsTTM": 5200, "roa": float("nan"), "dividendYield": "không phải số"},
        {"year": 2026, "quarter": 1, "pe": 25.0}]}
    r = market.parse_vci_ratios(payload)
    assert r == {"pe": 21.5, "pb": 4.2, "roe": 0.26, "eps": 5200.0, "market_cap": 2.1e14, "period": "2026Q3"}


@pytest.mark.parametrize("payload", [None, [], {}, {"data": []}, {"data": {"content": []}}, "chuỗi"])
def test_vci_ratios_empty_inputs(payload):
    assert market.parse_vci_ratios(payload) == {}


def test_vci_ratios_nested_content():
    assert market.parse_vci_ratios({"data": {"content": [{"year": 2026, "quarter": 2, "pb": 1.8}]}}) == {"pb": 1.8, "period": "2026Q2"}


# Cấu trúc thật của ``statistics-financial`` theo mã ETL của dlck-vn (MIT, đang chạy thật): phong bì ``successful``/``data``,
# mỗi dòng có ``yearReport`` và ``quarter`` (1–4 = quý, số liệu 4 quý gần nhất; 5 = cả năm).
def test_vci_ratios_real_envelope_prefers_quarterly_row_over_annual_row_of_same_year():
    payload = {"successful": True, "data": [
        {"yearReport": 2025, "quarter": 5, "pe": 14.0, "pb": 2.2},
        {"yearReport": 2026, "quarter": 4, "pe": 11.2, "pb": 1.7, "roe": 0.19, "afterTaxProfitMargin": 0.23, "marketCap": 3.4e14},
        {"yearReport": 2026, "quarter": 5, "pe": 99.0, "pb": 9.9},
        {"yearReport": 2026, "quarter": 3, "pe": 12.0}]}
    assert market.parse_vci_ratios(payload) == {"pe": 11.2, "pb": 1.7, "roe": 0.19, "market_cap": 3.4e14,
                                               "net_margin": 0.23, "period": "2026Q4"}


def test_vci_ratios_annual_only_company_is_labelled_by_year_not_quarter_five():
    payload = {"successful": True, "data": [{"yearReport": 2024, "quarter": 5, "pb": 0.8}, {"yearReport": 2025, "quarter": 5, "pb": 0.9}]}
    assert market.parse_vci_ratios(payload) == {"pb": 0.9, "period": "2025"}


def test_vci_ratios_newer_annual_row_beats_stale_quarterly_row():
    payload = {"data": [{"yearReport": 2023, "quarter": 4, "pe": 7.0}, {"yearReport": 2025, "quarter": 5, "pe": 9.0}]}
    assert market.parse_vci_ratios(payload) == {"pe": 9.0, "period": "2025"}
    newer_quarter = {"data": [{"yearReport": 2025, "quarter": 5, "pe": 9.0}, {"yearReport": 2026, "quarter": 1, "pe": 8.0}]}
    assert market.parse_vci_ratios(newer_quarter)["period"] == "2026Q1"


@pytest.mark.parametrize("row", [{"yearReport": True, "quarter": 2, "pe": 5.0}, {"yearReport": float("inf"), "pe": 5.0},
                                 {"yearReport": "2026", "quarter": "3", "pe": 5.0, "pb": True}])
def test_vci_ratios_odd_period_values_do_not_crash(row):
    r = market.parse_vci_ratios({"data": [row]})
    assert r["pe"] == 5.0 and "pb" not in r and r.get("period") in (None, "2026Q3")


def test_vci_ratios_unsuccessful_envelope_gives_nothing():
    assert market.parse_vci_ratios({"successful": False, "data": [{"yearReport": 2026, "quarter": 1, "pe": 9.0}]}) == {}


def test_fetch_vci_ratios_reports_empty_body_as_failure(route_fetcher):
    for body in ({}, {"successful": False, "msg": "x"}):
        with pytest.raises(FetchError, match="phản hồi rỗng cho FPT"):
            market.fetch_vci_ratios(route_fetcher({"statistics-financial": body}), "FPT")
    ok = {"successful": True, "data": [{"yearReport": 2026, "quarter": 3, "pe": 21.0}]}
    assert market.fetch_vci_ratios(route_fetcher({"statistics-financial": ok}), "FPT") == {"pe": 21.0, "period": "2026Q3"}
    assert market.fetch_vci_ratios(route_fetcher({"statistics-financial": {"successful": True, "data": None}}), "FPT") == {}


# ---------------------------------------------------------------- Entrade / VNDirect
def test_tv_ohlc_scales_thousand_dong_to_dong():
    payload = {"t": [T_2026_12_08, T_2026_12_09], "o": [25.1, 25.4], "h": [25.6, 25.9], "l": [25.0, 25.3], "c": [25.4, 25.75], "v": [10, 20]}
    df = market.parse_tv_ohlc(payload, 1000.0)
    assert list(df["close"]) == [25400.0, 25750.0] and list(df["volume"]) == [10, 20]
    assert list(market.parse_tv_ohlc(payload)["close"]) == [25.4, 25.75]          # chỉ số: giữ nguyên


@pytest.mark.parametrize("payload", [None, {}, {"s": "no_data"}, {"c": None}, []])
def test_tv_ohlc_bad_payload_gives_empty_frame(payload):
    df = market.parse_tv_ohlc(payload)
    assert df.empty and list(df.columns) == market.COLS


def test_fetch_entrade_uses_stock_or_index_path(route_fetcher):
    f = route_fetcher({"/ohlcs/stock": {"t": [T_2026_12_08], "o": [10], "h": [10], "l": [10], "c": [10], "v": [1]},
                       "/ohlcs/index": {"t": [T_2026_12_08], "o": [1300], "h": [1300], "l": [1300], "c": [1300], "v": [1]}})
    assert market.fetch_entrade_ohlc(f, "FPT", 30, False)["close"].iloc[0] == 10_000.0
    assert market.fetch_entrade_ohlc(f, "VNINDEX", 30, True)["close"].iloc[0] == 1300.0


# Dòng ``stock_prices`` / ``vnmarket_prices`` của VNDirect FInfo theo tên trường mà dlck-vn đang đọc.
def finfo_stock_row(day: str, close: float, ad_close: float | None, vol=1000, **extra) -> dict:
    row = {"code": "FPT", "date": day, "time": "15:02:10", "floor": "HOSE", "type": "STOCK",
           "open": close - 0.3, "high": close + 0.5, "low": close - 0.6, "close": close,
           "nmVolume": vol, "nmValue": vol * close * 1000, "ptVolume": 50.0, "ptValue": 5e6, **extra}
    if ad_close is not None:
        row.update(adOpen=ad_close - 0.3, adHigh=ad_close + 0.5, adLow=ad_close - 0.6, adClose=ad_close)
    return row


def test_vnd_finfo_stock_rows_use_adjusted_prices_and_convert_thousand_dong():
    payload = {"data": [
        finfo_stock_row("2026-12-09", 120.0, 100.0, vol=2000),
        finfo_stock_row("2026-12-08", 118.0, 98.5),
        finfo_stock_row("2026-12-10", 121.5, None, vol=3000),                    # thiếu giá điều chỉnh → dùng trọn bộ giá gốc
        finfo_stock_row("2026-12-08", 118.0, 98.0),                              # trùng ngày → giữ dòng sau
        finfo_stock_row("2026-12-07", 0.0, 0.0), finfo_stock_row("không phải ngày", 5.0, 5.0),
        "rác", None, {"date": "2026-12-06"}],
        "currentPage": 1, "size": 5000, "totalElements": 9, "totalPages": 3}
    df, pages = market.parse_vnd_finfo(payload)
    assert pages == 3 and list(df.columns) == market.COLS
    assert [d.strftime("%Y-%m-%d") for d in df["date"]] == ["2026-12-08", "2026-12-09", "2026-12-10"]
    assert list(df["close"]) == [98_000.0, 100_000.0, 121_500.0]
    assert df["open"].iloc[1] == pytest.approx(99_700.0) and df["high"].iloc[2] == pytest.approx(122_000.0)
    assert list(df["volume"]) == [1000.0, 2000.0, 3000.0]                        # khớp lệnh, không cộng thoả thuận


def test_vnd_finfo_index_rows_stay_in_points_and_take_accumulated_volume():
    payload = {"data": [
        {"code": "VNINDEX", "date": "2026-12-10", "open": 1688.1, "high": 1701.4, "low": 1684.0, "close": 1699.25,
         "change": 9.5, "nmVolume": 7.0e8, "ptVolume": 5.0e7, "accumulatedVol": 7.5e8, "adClose": 1.0},
        {"code": "VNINDEX", "date": "2026-12-09", "open": 1680.0, "high": 1692.0, "low": 1675.5, "close": 1689.75, "nmVolume": 6.0e8}]}
    df, pages = market.parse_vnd_finfo(payload, is_index=True)
    assert pages == 1 and list(df["close"]) == [1689.75, 1699.25]                 # không nhân 1000, không đọc adClose
    assert list(df["volume"]) == [6.0e8, 7.5e8]


@pytest.mark.parametrize("payload", [None, [], {}, {"data": None}, {"data": "x"}, "chuỗi"])
def test_vnd_finfo_bad_payload_gives_empty_frame(payload):
    df, pages = market.parse_vnd_finfo(payload)
    assert df.empty and list(df.columns) == market.COLS and pages == 0


def test_vnd_finfo_empty_page_keeps_page_count():
    df, pages = market.parse_vnd_finfo({"data": [], "totalPages": 2})
    assert df.empty and pages == 2
    assert market.parse_vnd_finfo({"data": [None], "totalPages": "nhiều"})[1] == 1


def test_fetch_vnd_finfo_builds_query_and_follows_pages(route_fetcher, monkeypatch):
    monkeypatch.setattr(market.time, "time", lambda: pd.Timestamp("2026-12-10T08:00:00Z").timestamp())
    asked = []

    def answer(url, kw):
        asked.append((url.rsplit("/", 1)[1], dict(kw["params"])))
        page = kw["params"]["page"]
        days = {1: ["2026-12-08", "2026-12-09"], 2: ["2026-12-09", "2026-12-10"]}[page]
        return {"data": [{"code": "VNINDEX", "date": d, "open": 1, "high": 1, "low": 1, "close": 1600.0 + i + page, "nmVolume": 1}
                         for i, d in enumerate(days)], "totalPages": 2}

    df = market.fetch_vnd_finfo_ohlc(route_fetcher({"api-finfo": answer}), "VNINDEX", 30, True)
    assert asked == [("vnmarket_prices", {"q": "code:VNINDEX~date:gte:2026-11-10", "sort": "date:asc", "size": 5000, "page": 1}),
                     ("vnmarket_prices", {"q": "code:VNINDEX~date:gte:2026-11-10", "sort": "date:asc", "size": 5000, "page": 2})]
    assert [d.strftime("%m-%d") for d in df["date"]] == ["12-08", "12-09", "12-10"]
    assert list(df["close"]) == [1601.0, 1602.0, 1603.0]                          # ngày trùng giữa hai trang: giữ trang sau

    asked.clear()
    one = {"data": [finfo_stock_row("2026-12-10", 120.0, 100.0)], "totalPages": 1}
    df = market.fetch_vnd_finfo_ohlc(route_fetcher({"api-finfo": lambda url, kw: asked.append(url) or one}), "FPT", 10, False)
    assert asked == ["https://api-finfo.vndirect.com.vn/v4/stock_prices"] and df["close"].iloc[0] == 100_000.0
    assert market.fetch_vnd_finfo_ohlc(route_fetcher({"api-finfo": {"data": []}}), "FPT", 10, False).empty


def test_fetch_vnd_finfo_never_asks_more_than_four_pages(route_fetcher):
    seen = []

    def answer(url, kw):
        seen.append(kw["params"]["page"])
        return {"data": [finfo_stock_row(f"2026-12-{kw['params']['page']:02d}", 10.0, 10.0)], "totalPages": 50}

    assert len(market.fetch_vnd_finfo_ohlc(route_fetcher({"api-finfo": answer}), "FPT", 10, False)) == 4 and seen == [1, 2, 3, 4]


# ---------------------------------------------------------------- Fmarket
MS_2024_01_01_VN = int(pd.Timestamp("2023-12-31T17:00:00Z").timestamp() * 1000)


def test_funds_list_classification_dates_and_dedup():
    payload = {"data": {"rows": [
        {"id": 23, "shortName": " dcds ", "name": "Quỹ Đầu tư Chứng khoán Năng động DC", "dataFundAssetType": {"code": "STOCK_FUND"},
         "owner": {"shortName": "DCVFM"}, "managementFee": 1.95, "firstIssueAt": MS_2024_01_01_VN, "nav": 98765.43,
         "productNavChange": {"updateAt": MS_2024_01_01_VN + 86_400_000}, "buyMinValue": 100000},
        {"id": 31, "code": "TPF", "name": "Quỹ trái phiếu", "dataFundAssetType": {"name": "Quỹ trái phiếu"}, "owner": {"name": "Công ty A"}},
        {"id": 40, "shortName": "CBF", "dataFundAssetType": {"name": "Quỹ cân bằng"}},
        {"id": 41, "shortName": "MMF1", "fundAssetType": "MMF"},
        {"id": 42, "shortName": "LA"},
        {"id": 23, "shortName": "DCDS-TRUNG"}, {"name": "thiếu id"}, "rác"]}}
    df = funds.parse_funds(payload).set_index("code")
    assert list(df.index) == ["CBF", "DCDS", "LA", "MMF1", "TPF"]             # sắp theo mã, bỏ id trùng và dòng hỏng
    assert df["type"].to_dict() == {"CBF": "BALANCED", "DCDS": "STOCK", "LA": "OTHER", "MMF1": "MMF", "TPF": "BOND"}
    d = df.loc["DCDS"]
    assert (d["id"], d["manager"], d["mgmt_fee"], d["inception"], d["nav_date"]) == (23, "DCVFM", 1.95, "2024-01-01", "2024-01-02")
    assert df.loc["TPF", "manager"] == "Công ty A" and pd.isna(df.loc["TPF", "inception"])   # thiếu ngày → rỗng, không bịa


@pytest.mark.parametrize("payload", [None, {}, {"data": None}, {"data": {"rows": None}}])
def test_funds_list_empty(payload):
    df = funds.parse_funds(payload)
    assert df.empty and "nav_date" in df.columns


def test_nav_history_sorted_deduped_and_cleaned():
    payload = {"data": [{"navDate": "2026-12-09", "nav": 10100.5}, {"navDate": "2026-12-08", "nav": 10000},
                        {"navDate": "2026-12-09", "nav": 10111.0}, {"navDate": "2026-12-10", "nav": 0},
                        {"navDate": "không phải ngày", "nav": 5}, {"navDate": "2026-12-11", "nav": None}, {"nav": 3}]}
    s = funds.parse_nav(payload)
    assert list(s.index.strftime("%Y-%m-%d")) == ["2026-12-08", "2026-12-09"]
    assert list(s) == [10000.0, 10111.0]
    assert funds.parse_nav(None).empty and funds.parse_nav({"data": []}).empty


def test_fund_detail_merges_holdings_assets_and_fees():
    payload = {"data": {
        "productTopHoldingList": [{"stockCode": "FPT", "netAssetPercent": 9.5, "industry": "Công nghệ", "updateAt": MS_2024_01_01_VN},
                                  {"stockCode": "MWG", "netAssetPercent": 7.25}, {"stockCode": None, "netAssetPercent": 3}],
        "productTopHoldingBondList": [{"stockCode": "TP01", "netAssetPercent": 8.0}],
        "productAssetHoldingList": [{"assetType": {"name": "Cổ phiếu"}, "assetPercent": 88.2}, {"assetType": None, "assetPercent": 11.8},
                                    {"assetType": {"name": "bỏ"}, "assetPercent": None}],
        "productFeeList": [{"type": "BUY", "fee": 0, "beginVolume": 0, "endVolume": None, "feeUnitType": "MONEY"},
                           {"type": "SELL", "fee": 1.5, "beginVolume": 0, "endVolume": 12, "feeUnitType": "MONTH"}, {"type": "x", "fee": None}]}}
    d = funds.parse_detail(payload)
    assert [(h["code"], h["kind"], h["pct"]) for h in d["top"]] == [("FPT", "Cổ phiếu", 9.5), ("TP01", "Trái phiếu", 8.0), ("MWG", "Cổ phiếu", 7.25)]
    assert d["assets"] == [{"name": "Cổ phiếu", "pct": 88.2}, {"name": "", "pct": 11.8}]
    assert [(x["type"], x["fee"], x["to"]) for x in d["fees"]] == [("BUY", 0.0, None), ("SELL", 1.5, 12)]
    assert d["holdings_date"] == "2024-01-01"
    assert funds.parse_detail(None) == {"top": [], "assets": [], "fees": [], "holdings_date": None}


def test_fund_detail_keeps_top_ten_only():
    payload = {"data": {"productTopHoldingList": [{"stockCode": f"M{i:02d}", "netAssetPercent": i} for i in range(1, 16)]}}
    top = funds.parse_detail(payload)["top"]
    assert len(top) == 10 and top[0]["pct"] == 15.0 and top[-1]["pct"] == 6.0


# ---------------------------------------------------------------- vàng, tỷ giá
@pytest.mark.parametrize("raw,expected", [("25,130.00", 25130.0), (25130, 25130.0), (" 1,234 ", 1234.0), ("-", None),
                                          ("", None), (None, None), ("abc", None), (float("nan"), None)])
def test_num(raw, expected):
    assert macro._num(raw) == expected


def test_btmc_board_converts_chi_to_luong_and_picks_sjc_bar():
    payload = {"DataList": {"Data": [
        {"@row": "1", "@n_1": "VÀNG RỒNG THĂNG LONG (Vàng BTMC)", "@pb_1": "10250000", "@ps_1": "10550000", "@d_1": "10/12/2026 09:05"},
        {"@row": "2", "@n_2": "NHẪN TRÒN TRƠN SJC", "@pb_2": "10300000", "@ps_2": "10600000"},
        {"@row": "3", "@n_3": "VÀNG MIẾNG SJC (Vàng SJC)", "@pb_3": "10400000", "@ps_3": "10650000", "@d_3": "10/12/2026 09:05"},
        {"@row": "4", "@n_4": "Dòng thiếu giá", "@pb_4": "0", "@ps_4": ""}]}}
    items = macro.parse_btmc(payload)
    assert len(items) == 3
    sjc = macro.pick_sjc(items)
    assert sjc["name"].startswith("VÀNG MIẾNG SJC") and sjc["buy"] == 104_000_000 and sjc["sell"] == 106_500_000
    assert sjc["updated"] == "10/12/2026 09:05"
    assert macro.pick_sjc(items[:2])["name"] == "NHẪN TRÒN TRƠN SJC"             # không có "miếng" thì lấy dòng SJC đầu tiên
    assert macro.pick_sjc(items[:1]) is None and macro.pick_sjc([]) is None


def test_btmc_single_row_object_and_empty():
    one = {"DataList": {"Data": {"@n_7": "VÀNG MIẾNG SJC", "@pb_7": "10,400,000", "@ps_7": "10,650,000"}}}
    assert macro.parse_btmc(one)[0]["sell"] == 106_500_000
    assert macro.parse_btmc(None) == [] and macro.parse_btmc({"DataList": None}) == []


def test_giavang_units():
    payload = {"data": [{"type_code": "SJL1L10", "buy": 10400, "sell": 10650, "update_time": 1765331100},
                        {"type_code": "XAUUSD", "buy": 4310.5, "sell": 4311.2}, {"type_code": "LOI", "buy": 0, "sell": 5}]}
    items = macro.parse_giavang(payload)
    assert items[0] == {"name": "Vàng miếng SJC", "code": "SJL1L10", "buy": 104_000_000, "sell": 106_500_000, "updated": "1765331100"}
    assert items[1]["sell"] == 4311.2 and len(items) == 2
    assert macro.pick_sjc(items)["code"] == "SJL1L10"


def test_vietcombank_rates():
    payload = {"Data": [{"currencyCode": "usd", "cash": "26,010.00", "transfer": "26,040.00", "sell": "26,400.00"},
                        {"currencyCode": "JPY", "cash": "-", "transfer": "168.5", "sell": "178.2"}, {"currencyCode": "XXX", "sell": "-"}]}
    fx = macro.parse_vcb(payload)
    assert fx["USD"] == {"cash": 26010.0, "transfer": 26040.0, "sell": 26400.0}
    assert fx["JPY"]["cash"] is None and "XXX" not in fx
    assert macro.parse_vcb(None) == {}


# ---------------------------------------------------------------- Yahoo, Binance, World Bank
def test_yahoo_chart_series():
    payload = {"chart": {"result": [{"timestamp": [T_2026_12_08, T_2026_12_09, T_2026_12_09 + 3600, T_2026_12_10],
                                     "indicators": {"quote": [{"close": [26000.0, None, 26050.0, 0]}]}}]}}
    s = macro.parse_yahoo_chart(payload)
    assert list(s) == [26000.0, 26050.0] and s.index.is_monotonic_increasing and not s.index.has_duplicates


@pytest.mark.parametrize("payload", [None, {}, {"chart": {"result": None}}, {"chart": {"result": []}}, {"chart": {"error": "x"}}])
def test_yahoo_chart_bad_payload(payload):
    assert macro.parse_yahoo_chart(payload).empty


def yahoo_fx_payload(meta) -> dict:
    """Cặp tỷ giá mùa hè: nến ngày mở lúc 0 giờ London = 23:00 UTC hôm trước; nến cuối là nến đang chạy trong ngày."""
    ts = [int(pd.Timestamp(x).timestamp()) for x in ("2026-07-06T23:00:00Z", "2026-07-07T23:00:00Z", "2026-07-08T09:30:00Z")]
    res = {"timestamp": ts, "indicators": {"quote": [{"close": [26100.0, 26110.0, 26120.0]}]}}
    if meta is not None:
        res["meta"] = meta
    return {"chart": {"result": [res]}}


def test_yahoo_chart_dates_follow_exchange_timezone():
    s = macro.parse_yahoo_chart(yahoo_fx_payload({"exchangeTimezoneName": "Europe/London", "gmtoffset": 3600}))
    assert [d.strftime("%Y-%m-%d") for d in s.index] == ["2026-07-07", "2026-07-08"]
    assert list(s) == [26100.0, 26120.0]                                          # nến đang chạy đè nến mở đầu ngày 08/07


@pytest.mark.parametrize("meta,first_day", [
    ({"exchangeTimezoneName": "Sao/Hoa", "gmtoffset": 3600}, "2026-07-07"),      # tên múi giờ lạ → dùng gmtoffset
    ({"gmtoffset": 3600}, "2026-07-07"),
    ({"exchangeTimezoneName": "", "gmtoffset": "x"}, "2026-07-06"),              # không dùng được gì → UTC như trước
    (None, "2026-07-06"), ("không phải dict", "2026-07-06")])
def test_yahoo_chart_timezone_fallbacks(meta, first_day):
    s = macro.parse_yahoo_chart(yahoo_fx_payload(meta))
    assert s.index[0].strftime("%Y-%m-%d") == first_day and s.index.is_monotonic_increasing


def test_fetch_yahoo_asks_for_an_explicit_period(route_fetcher, monkeypatch):
    monkeypatch.setattr(macro.time, "time", lambda: 1_800_000_000)
    asked = {}
    f = route_fetcher({"chart/GC=F": lambda url, kw: asked.update(kw["params"]) or yahoo_fx_payload(None)})
    assert len(macro.fetch_yahoo(f, "GC=F", years=2)) == 3
    assert asked == {"period1": 1_800_000_000 - int(2 * 365.25 * 86400), "period2": 1_800_000_000, "interval": "1d"}


def test_binance_klines_and_paging(route_fetcher):
    day = 86_400_000
    t0 = int(pd.Timestamp("2026-01-01").timestamp() * 1000)
    page_new = [[t0 + i * day, "1", "2", "0.5", str(100 + i), "9"] for i in range(1000, 2000)]
    page_old = [[t0 + i * day, "1", "2", "0.5", str(100 + i), "9"] for i in range(700, 1001)]   # trùng 1 nến với trang mới
    asked = []

    def answer(url, kw):
        asked.append(dict(kw["params"]))
        return page_new if "endTime" not in kw["params"] else page_old

    s = macro.fetch_btc(route_fetcher({"klines": answer}))
    assert asked[0] == {"symbol": "BTCUSDT", "interval": "1d", "limit": 1000}
    assert asked[1]["endTime"] == t0 + 1000 * day - 1 and len(asked) == 2            # trang 2 < 1000 nến → dừng
    assert len(s) == 1300 and s.index.is_monotonic_increasing and not s.index.has_duplicates
    assert s.iloc[0] == 800.0 and s.iloc[-1] == 2099.0
    assert macro.parse_klines([["bad"], None, [t0, "1", "1", "1", "0", "1"]]).empty


def test_fetch_btc_survives_empty_first_page(route_fetcher):
    assert macro.fetch_btc(route_fetcher({"klines": []})).empty


def test_worldbank_indicator():
    payload = [{"page": 1}, [{"date": "2024", "value": 4.82}, {"date": "2023", "value": None}, {"date": "2022", "value": "5.1"},
                             {"date": "abc", "value": 1}]]
    assert macro.parse_worldbank(payload) == {2022: 5.1, 2024: 4.82}
    for bad in (None, [], [{"message": "x"}], {"x": 1}, [{}, None]):
        assert macro.parse_worldbank(bad) == {}


def test_every_fetcher_propagates_network_failure(route_fetcher):
    f = route_fetcher({})
    for call in (lambda: market.fetch_vci_listing(f), lambda: funds.fetch_funds(f), lambda: macro.fetch_gold_btmc(f),
                 lambda: macro.fetch_fx_vcb(f, "2026-12-10"), lambda: macro.fetch_worldbank(f, macro.WB_CPI)):
        with pytest.raises(requests.ConnectionError):
            call()
