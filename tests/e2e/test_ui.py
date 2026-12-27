"""Kiểm thử giao diện đầu–cuối trên bản dựng dữ liệu mẫu, bằng Chromium không giao diện.

Mỗi kiểm thử mở trang như người dùng thật, thao tác rồi đối chiếu con số hiển thị với gói JSON do Python tính.
Mọi lỗi console, lỗi script, yêu cầu mạng hỏng đều làm kiểm thử thất bại.
"""
import json
import math
import re

import pytest

from fmt_vn import vn_money, vn_num, vn_pct

VIEWS = [
    ("tong-quan", "100 triệu đồng gửi vào mỗi kênh, nay thành bao nhiêu?", "tong-quan"),
    ("kenh-dau-tu", "So sánh các kênh đầu tư", "kenh-dau-tu"),
    ("quy-mo", "Quỹ mở tại Việt Nam", "quy-mo"),
    ("quy-mo-QMCP02", "QMCP02", "quy-mo"),
    ("co-phieu", "Bộ lọc cổ phiếu", "co-phieu"),
    ("co-phieu-M02", "M02", "co-phieu"),
    ("cong-cu", "Công cụ tính", "cong-cu"),
    ("danh-muc", "Danh mục của tôi", "danh-muc"),
    ("kien-thuc", "Kiến thức đầu tư", "kien-thuc"),
    ("bai-lai-kep", "Lãi kép là gì", "kien-thuc"),
    ("du-lieu", "Trạng thái dữ liệu", None),
    ("phuong-phap", "Phương pháp và nguồn dữ liệu", None),
    ("mien-tru", "Miễn trừ trách nhiệm", None),
    ("quyen-rieng-tu", "Quyền riêng tư", None),
    ("gioi-thieu", "Giới thiệu", None),
]


# ---------------------------------------------------------------- mọi màn hình
@pytest.mark.parametrize("name,title,nav", VIEWS, ids=[v[0] for v in VIEWS])
def test_view_renders_cleanly(session, name, title, nav):
    page = session.open(name)
    assert session.text("#app h1") == title
    assert page.locator("#app h1").count() == 1
    assert page.title() == f"{title} | Đầu Tư Tỉnh Táo"
    current = page.locator('.nav a[aria-current="page"]')
    assert (current.count(), current.first.get_attribute("data-nav") if nav else None) == ((1, nav) if nav else (0, None))
    assert session.overflow_x() <= 0, "trang bị tràn ngang ở 1280px"
    assert page.locator("#demo-flag").is_visible()                         # dữ liệu mẫu luôn có nhãn
    assert "không phải khuyến nghị mua bán hay tư vấn đầu tư" in session.text("footer.ftr")
    assert "undefined" not in page.locator("#app").inner_text() and "NaN" not in page.locator("#app").inner_text()
    assert not re.search(r"(?<![\w.])null(?![\w.])", page.locator("#app").inner_text())
    assert session.problems == []


@pytest.mark.parametrize("name", [v[0] for v in VIEWS])
def test_mobile_layout_has_no_horizontal_overflow(make_session, name):
    s = make_session(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = s.open(name)
    assert s.overflow_x() <= 0, f"{name}: tràn ngang trên màn 390px"
    assert page.locator("#app h1").is_visible()
    widths = page.evaluate("Array.from(document.querySelectorAll('#app .fig, #app .boxed, #app .tile, #app .panel')).map(e => e.getBoundingClientRect().right)")
    assert all(w <= 391 for w in widths), "khối nội dung vượt mép phải màn hình"
    assert s.problems == []


def test_board_shows_indices_and_reference_prices(session, data):
    session.open("tong-quan")
    cells = session.texts("#board .cell")
    assert len(cells) == 7                                                # 4 chỉ số + vàng + USD + tiền gửi
    vn = data["market"]["indices"][0]
    assert cells[0].startswith("VN-Index") and vn_num(vn["last"], 2) in cells[0] and vn_num(abs(vn["pts_1d"]), 2) in cells[0]
    assert ("▲" in cells[0]) == (vn["chg_1d"] > 0) and ("▼" in cells[0]) == (vn["chg_1d"] < 0)   # hướng không chỉ dựa vào màu
    assert "tr/lượng" in cells[4] and vn_num(data["market"]["spot"]["gold"]["sell"] / 1e6, 2) in cells[4]
    assert vn_num(data["market"]["spot"]["deposit"]["rate_12m"], 1) + "%/năm" in cells[6]


# ---------------------------------------------------------------- trang chủ
def growth(data, key, start_year, amount=100e6):
    ch = data["channels"]
    base = ch["months"].index(f"{start_year - 1}-12")
    lv = ch["levels"][key]
    return amount * lv[-1] / lv[base]


def list_values(session) -> dict[str, str]:
    names = session.texts("#app .panel .mlist .nm")
    vals = [v.split("\n")[0].strip() for v in session.texts("#app .panel .mlist .fg")]
    return dict(zip(names, vals))


def test_home_growth_numbers_match_python(session, data):
    page = session.open("tong-quan")
    assert session.text(".fig .figtitle") == "100 triệu bỏ vào mỗi kênh từ đầu năm 2016"
    shown = list_values(session)
    names = {c["key"]: c["name"] for c in data["channels"]["channels"]}
    assert set(shown) == {names[k] for k in names if k != "btc"}           # Bitcoin mặc định ẩn
    for key in ("vnindex", "fund_stock", "fund_bond", "gold", "deposit", "usd"):
        assert shown[names[key]] == vn_money(growth(data, key, 2016)), key
    order = sorted((k for k in names if k != "btc"), key=lambda k: -growth(data, k, 2016))
    assert list(shown) == [names[k] for k in order]                        # xếp từ cao xuống thấp
    assert page.locator(".fig .legend button").count() == 6 and page.locator(".fig .canvas canvas").count() >= 1
    assert session.problems == []


def test_home_controls_recompute(session, data):
    page = session.open("tong-quan")
    names = {c["key"]: c["name"] for c in data["channels"]["channels"]}
    page.select_option("#g-year", "2021")
    assert session.text(".fig .figtitle") == "100 triệu bỏ vào mỗi kênh từ đầu năm 2021"
    assert list_values(session)[names["vnindex"]] == vn_money(growth(data, "vnindex", 2021))
    page.fill("#g-amount", "250")
    assert session.text(".fig .figtitle") == "250 triệu bỏ vào mỗi kênh từ đầu năm 2021"
    assert list_values(session)[names["deposit"]] == vn_money(growth(data, "deposit", 2021, 250e6))
    nominal = list_values(session)
    page.check("#g-real")
    assert "đã trừ lạm phát" in session.text(".fig figcaption .sub")
    real = list_values(session)
    assert real != nominal and "lạm phát" in session.text("#app p.note")
    page.uncheck("#g-real")
    page.check("#g-btc")
    assert page.locator(".fig .legend button").count() == 7 and names["btc"] in list_values(session)
    assert list_values(session)[names["btc"]] == vn_money(growth(data, "btc", 2021, 250e6))
    assert session.problems == []


def test_home_real_values_use_cpi_deflator(session, data):
    page = session.open("tong-quan")
    page.select_option("#g-year", "2025")
    page.check("#g-real")
    ch = data["channels"]
    months = ch["months"][ch["months"].index("2024-12"):]
    deflator = 1.0
    for ym in months[1:]:
        deflator *= (1 + ch["cpi"][ym[:4]]) ** (1 / 12)
    name = [c["name"] for c in ch["channels"] if c["key"] == "deposit"][0]
    assert list_values(session)[name] == vn_money(growth(data, "deposit", 2025) / deflator)


def test_chart_legend_toggle_and_table_view(session):
    page = session.open("tong-quan")
    first = page.locator(".fig .legend button").first
    assert first.get_attribute("aria-pressed") == "true"
    first.click()
    assert first.get_attribute("aria-pressed") == "false"
    toggle = page.get_by_role("button", name="Xem bảng số liệu").first
    assert toggle.get_attribute("aria-expanded") == "false"
    toggle.click()
    table = page.locator(".fig table.tbl").first
    assert table.is_visible() and table.locator("thead th").count() == 7   # cột kỳ + 6 kênh
    assert table.locator("tbody tr").last.locator("td").first.inner_text() == "Đến 10/12/2026"     # năm chưa trọn ghi rõ ngày
    assert table.locator("tbody tr").first.locator("td").first.inner_text() == "Hết năm 2015"
    assert page.get_by_role("button", name="Ẩn bảng số liệu").first.get_attribute("aria-expanded") == "true"
    assert session.problems == []


def test_index_tiles(session, data):
    page = session.open("tong-quan")
    tiles = page.locator(".tile[data-index]")
    assert tiles.count() == 4
    vn = data["market"]["indices"][0]
    text = tiles.first.inner_text()
    assert vn_num(vn["last"], 2) in text and vn_pct(vn["chg_1d"], 2) in text and vn_pct(vn["ret"]["1Y"], 1) in text
    assert tiles.first.locator("svg path").count() == 2                    # đường xu hướng + vùng tô
    b = data["market"]["breadth"]
    assert f'{b["up"]}/{b["n"]}' in page.locator("#app").inner_text() and f'{b["above_ma200"]}/{b["n_ma200"]}' in page.locator("#app").inner_text()


# ---------------------------------------------------------------- kênh đầu tư
def test_channel_table_values_and_sorting(session, data):
    page = session.open("kenh-dau-tu")
    table = page.locator("#app table.tbl").first
    rows = table.locator("tbody tr")
    assert rows.count() == 7
    chans = data["channels"]["channels"]
    by5 = sorted(chans, key=lambda c: -(c["cagr_5y"] if c["cagr_5y"] is not None else -9))
    assert rows.first.locator("td").first.inner_text().strip() == by5[0]["name"]      # mặc định sắp theo 5 năm, cao trước
    cells = rows.first.locator("td").all_inner_texts()
    top = by5[0]
    assert cells[1].strip() == vn_pct(top["ret_1y"]) and cells[3].strip() == vn_pct(top["cagr_5y"])
    assert cells[5].strip() == vn_pct(top["vol"], 1, False) and cells[6].strip() == vn_pct(top["mdd"], 1, False)
    assert cells[9].strip() == f'{top["pos_years"]}/{top["n_years"]}'
    table.get_by_role("button", name="Sụt giảm sâu nhất").click()           # lần bấm đầu: sâu nhất lên trước
    worst = min(chans, key=lambda c: c["mdd"])
    assert rows.first.locator("td").first.inner_text().strip() == worst["name"]
    header = table.locator("thead th", has_text="Sụt giảm sâu nhất")
    assert header.get_attribute("aria-sort") == "ascending"                 # trạng thái sắp xếp nằm trên ô tiêu đề cột
    assert table.locator('thead th[aria-sort="ascending"], thead th[aria-sort="descending"]').count() == 1
    table.get_by_role("button", name="Sụt giảm sâu nhất").click()
    assert header.get_attribute("aria-sort") == "descending"
    assert rows.first.locator("td").first.inner_text().strip() == max(chans, key=lambda c: c["mdd"])["name"]
    assert vn_pct(data["channels"]["rf"], 1, False) in page.locator("#app").inner_text()
    assert session.problems == []


def test_channel_yearly_heat_table_and_correlation(session, data):
    page = session.open("kenh-dau-tu")
    ch = data["channels"]
    heat = page.locator("table.heat").first
    years = ch["years"][-12:]
    head = heat.locator("thead th").all_inner_texts()
    assert head[1:] == [f"{y}*" if y == ch["ytd_year"] else str(y) for y in years]
    first_row = heat.locator("tbody tr").first.locator("td").all_inner_texts()
    assert first_row == [vn_pct(v, 0) if v is not None else "—" for v in ch["yearly"]["vnindex"][-12:]]
    assert heat.locator("tbody tr").last.locator("th").inner_text() == "Lạm phát (CPI)"
    assert f'* {ch["ytd_year"]}: từ đầu năm đến 10/12/2026' in page.locator("#app").inner_text()
    corr = page.locator("table.heat").nth(1)
    assert corr.locator("tbody tr").count() == 7
    diag = [corr.locator("tbody tr").nth(i).locator("td").nth(i).inner_text() for i in range(7)]
    assert diag == ["1,00"] * 7


def test_channel_scatter_period_switch_and_tax_table(session, data):
    page = session.open("kenh-dau-tu")
    assert "10 năm" in session.text("#app .sec:has(h2:text('Lợi nhuận đi kèm biến động')) .figtitle")
    page.get_by_role("button", name="5 năm", exact=True).click()
    assert "5 năm" in session.text("#app .sec:has(h2:text('Lợi nhuận đi kèm biến động')) .figtitle")
    assert page.get_by_role("button", name="5 năm", exact=True).get_attribute("aria-pressed") == "true"
    tax = page.locator("#app .sec:has(h2:text('Thuế thu nhập cá nhân')) table")
    assert tax.locator("tbody tr").count() == len(data["reference"]["taxes"])
    assert "0,1% trên giá trị bán" in tax.inner_text() and "109/2025/QH15" in tax.inner_text()
    assert session.problems == []


# ---------------------------------------------------------------- quỹ mở
def fund_rows(page):
    return page.locator("#app .boxed table.tbl tbody tr")


def test_fund_filters_search_and_sort(session, data):
    page = session.open("quy-mo")
    funds = data["funds"]["rows"]
    assert fund_rows(page).count() == len(funds) == 24
    top = max((f for f in funds if f["ret"]["YTD"] is not None), key=lambda f: f["ret"]["YTD"])
    assert fund_rows(page).first.locator("a.sym").inner_text() == top["code"]          # mặc định: từ đầu năm cao nhất
    page.get_by_role("button", name="Trái phiếu (8)").click()
    assert fund_rows(page).count() == 8
    assert all("Trái phiếu" in t for t in fund_rows(page).all_inner_texts())
    page.get_by_role("button", name="Tất cả").click()
    page.fill("#fund-q", "qmcp02")
    assert fund_rows(page).count() == 1 and fund_rows(page).first.locator("a.sym").inner_text() == "QMCP02"
    page.fill("#fund-q", "không có quỹ nào tên thế này")
    assert fund_rows(page).count() == 1 and "Không có dòng nào khớp bộ lọc" in fund_rows(page).first.inner_text()
    page.fill("#fund-q", "")
    page.select_option("#fund-age", "5")
    assert fund_rows(page).count() == sum(1 for f in funds if f["age_years"] >= 5)
    page.select_option("#fund-age", "0")
    page.get_by_role("button", name="Phí quản lý").click()                  # lần đầu: phí thấp trước
    cheapest = min(funds, key=lambda f: f["mgmt_fee"])
    assert fund_rows(page).first.locator("a.sym").inner_text() == cheapest["code"]
    assert session.problems == []


def test_fund_row_values(session, data):
    page = session.open("quy-mo")
    page.fill("#fund-q", "QMTP05")
    f = [x for x in data["funds"]["rows"] if x["code"] == "QMTP05"][0]
    cells = [c.strip() for c in fund_rows(page).first.locator("td").all_inner_texts()]
    assert cells[10] == "Trái phiếu" and cells[1] == vn_pct(f["ret"]["YTD"]) and cells[3] == vn_pct(f["ret"]["1Y"]) and cells[4] == vn_pct(f["cagr"]["3Y"])
    assert cells[6] == vn_pct(f["vol_1y"], 1, False) and cells[7] == vn_pct(f["mdd"], 1, False)
    assert cells[8] == vn_num(f["sharpe_3y"], 2) and cells[9] == vn_num(f["mgmt_fee"], 2) + "%" and cells[11] == vn_num(f["age_years"], 1)


def test_fund_compare_up_to_four(session):
    page = session.open("quy-mo")
    box = page.locator("#fund-compare")
    assert "Tích chọn 2 đến 4 quỹ" in box.inner_text()
    checks = page.locator('#app .boxed tbody input[type="checkbox"]')
    checks.nth(0).check()
    assert "Tích chọn 2 đến 4 quỹ" in box.inner_text()                     # một quỹ chưa đủ để so sánh
    checks.nth(1).check()
    page.wait_for_selector("#fund-compare figure.fig canvas")
    assert box.locator(".legend button").count() == 2 and box.locator(".figtitle").inner_text().startswith("So sánh ")
    checks.nth(2).check(); checks.nth(3).check()
    page.wait_for_function("document.querySelectorAll('#fund-compare .legend button').length === 4")
    checks.nth(4).click()                                                 # quỹ thứ năm bị từ chối
    assert not checks.nth(4).is_checked() and box.locator(".legend button").count() == 4
    colours = page.evaluate("Array.from(document.querySelectorAll('#fund-compare .legend .key')).map(k => getComputedStyle(k).getPropertyValue('--k'))")
    assert len(set(colours)) == 4                                         # mỗi quỹ một màu riêng
    checks.nth(1).uncheck()
    page.wait_for_function("document.querySelectorAll('#fund-compare .legend button').length === 3")
    after = page.evaluate("Array.from(document.querySelectorAll('#fund-compare .legend .key')).map(k => getComputedStyle(k).getPropertyValue('--k'))")
    assert set(after) < set(colours) and after[0] == colours[0]            # bỏ một quỹ không làm đổi màu quỹ còn lại
    assert session.problems == []


def test_fund_detail(session, data):
    page = session.open("quy-mo")
    page.fill("#fund-q", "QMCP02")
    fund_rows(page).first.locator("a.sym").click()
    session.settle()
    assert page.url.endswith("#quy-mo-QMCP02") and session.text("#app h1") == "QMCP02"
    f = [x for x in data["funds"]["rows"] if x["code"] == "QMCP02"][0]
    tiles = dict(zip(session.texts("#app .tiles .tile .lab"), session.texts("#app .tiles .tile .val")))
    assert tiles[f"NAV/chứng chỉ quỹ · 10/12/2026"] == vn_num(f["nav"], 2)
    assert tiles["1 năm"] == vn_pct(f["ret"]["1Y"]) and tiles["Sụt giảm sâu nhất"] == vn_pct(f["mdd"], 1, False)
    assert tiles["Phí quản lý"] == vn_num(f["mgmt_fee"], 2) + "%/năm"
    assert session.text("figure.fig .figtitle") == "NAV mỗi chứng chỉ quỹ"
    page.check("#fund-vs")
    assert session.text("figure.fig .figtitle") == "QMCP02 so với VN-Index" and page.locator("figure.fig .legend button").count() == 2
    page.get_by_role("button", name="1 năm", exact=True).click()
    assert "Cả hai quy về 100" in session.text("figure.fig figcaption .sub")
    det = data["funds"]["details"][str(f["id"])]
    holdings = page.locator("#app .sec:has(h2:text('Quỹ đang nắm giữ gì')) table tbody tr")
    assert holdings.count() == len(det["top"]) and det["top"][0]["code"] in holdings.first.inner_text()
    assert f'{f["roll_1y"]["n"]:,}'.replace(",", ".") in page.locator("#app").inner_text()
    page.locator("#app a", has_text="Bảng quỹ mở").click()
    session.settle()
    assert session.text("#app h1") == "Quỹ mở tại Việt Nam"
    assert session.problems == []


def test_unknown_fund_and_stock_show_friendly_message(session):
    page = session.open("quy-mo-KHONGCO")
    assert session.text("#app h1") == "Không có quỹ KHONGCO" and "không có trong dữ liệu" in page.locator("#app .empty").inner_text()
    session.go("co-phieu-ZZZ")
    assert session.text("#app h1") == "Không có mã ZZZ" and "không nằm trong danh mục" in page.locator("#app .empty").inner_text()
    assert session.problems == []


# ---------------------------------------------------------------- cổ phiếu
def stock_rows(page):
    return page.locator("#app .boxed table.tbl tbody tr")


def count_text(session):
    return session.text('#app p[aria-live="polite"]')


def test_stock_filters(session, data):
    page = session.open("co-phieu")
    rows = data["stocks"]["rows"]
    assert stock_rows(page).count() == 40 and count_text(session) == "40/40 mã khớp bộ lọc"
    liquid = max(rows, key=lambda r: r["adv_20"])
    assert stock_rows(page).first.locator("a.sym").inner_text() == liquid["symbol"]    # mặc định: thanh khoản cao trước
    page.select_option("#st-sector", "Ngân hàng")
    n_bank = sum(1 for r in rows if r["sector"] == "Ngân hàng")
    assert stock_rows(page).count() == n_bank and count_text(session) == f"{n_bank}/40 mã khớp bộ lọc"
    page.select_option("#st-sector", "ALL")
    page.select_option("#st-ex", "HNX")
    assert stock_rows(page).count() == sum(1 for r in rows if r["exchange"] == "HNX") == 10
    page.select_option("#st-ex", "ALL")
    page.fill("#st-pe", "10")
    want = [r for r in rows if r["pe"] is not None and 0 < r["pe"] <= 10]
    assert stock_rows(page).count() == len(want) > 0
    page.fill("#st-roe", "15")
    want = [r for r in want if r["roe"] is not None and r["roe"] * 100 >= 15]
    assert count_text(session) == f"{len(want)}/40 mã khớp bộ lọc"
    page.fill("#st-pe", ""); page.fill("#st-roe", "")
    page.check("#st-ma")
    assert count_text(session) == f'{sum(1 for r in rows if r["ma200"] and r["price"] > r["ma200"])}/40 mã khớp bộ lọc'
    page.uncheck("#st-ma")
    page.fill("#st-adv", "999999")
    assert count_text(session) == "0/40 mã khớp bộ lọc" and "Không có dòng nào khớp bộ lọc" in stock_rows(page).first.inner_text()
    page.fill("#st-adv", "")
    page.fill("#st-q", "công ty mẫu 07")
    assert stock_rows(page).count() == 1 and stock_rows(page).first.locator("a.sym").inner_text() == "M07"
    assert session.problems == []


def test_stock_row_and_detail_values(session, data):
    page = session.open("co-phieu")
    page.fill("#st-q", "M07")
    r = [x for x in data["stocks"]["rows"] if x["symbol"] == "M07"][0]
    cells = [c.strip() for c in stock_rows(page).first.locator("td").all_inner_texts()]
    assert cells[1] == r["sector"] and cells[2] == vn_num(r["price"]) and cells[3] == vn_pct(r["chg_1d"]) and cells[5] == vn_pct(r["ret"]["1Y"])
    assert cells[6] == vn_num(r["pe"], 1) and cells[7] == vn_num(r["pb"], 1) and cells[8] == vn_pct(r["roe"], 1, False)
    assert cells[11] == vn_num(r["adv_20"], 1)
    stock_rows(page).first.locator("a.sym").click()
    session.settle()
    assert session.text("#app h1") == "M07"
    tiles = dict(zip(session.texts("#app .tiles .tile .lab"), session.texts("#app .tiles .tile .val")))
    assert tiles["Giá đóng cửa · 10/12/2026"] == vn_num(r["price"]) + " ₫" and tiles["P/E"] == vn_num(r["pe"], 1)
    assert tiles["Vốn hoá"] == vn_money(r["mcap"] * 1e9) and tiles["Beta 1 năm"] == vn_num(r["beta_1y"], 2)
    scores = dict(zip([t.split(" · ")[0] for t in session.texts("#app .mlist .nm")], session.texts("#app .mlist .fg")))
    assert scores["Định giá"] == f'{vn_num(r["pct"]["value"])}/100' and scores["Ổn định"] == f'{vn_num(r["pct"]["stability"])}/100'
    assert "không phải đánh giá triển vọng hay lời khuyên giao dịch" in page.locator("#app").inner_text()
    for label in ("6 tháng", "3 năm", "Toàn bộ"):
        page.get_by_role("button", name=label, exact=True).click()
        assert page.get_by_role("button", name=label, exact=True).get_attribute("aria-pressed") == "true"
    page.get_by_role("button", name="Xem bảng số liệu").click()
    assert page.locator("figure.fig table tbody tr").first.locator("td").first.inner_text() == "12/2026"
    assert session.problems == []


def test_table_sort_puts_missing_values_last(session):
    page = session.open("co-phieu")
    page.route("**/data/stocks.json*", lambda route: route.continue_())     # không đổi dữ liệu, chỉ kiểm tra hành vi sắp xếp
    table = page.locator("#app .boxed table.tbl")
    table.get_by_role("button", name="P/E").click()
    vals = [t.strip() for t in table.locator("tbody tr td:nth-child(7)").all_inner_texts()]
    nums = [float(v.replace(".", "").replace(",", ".")) for v in vals if v != "—"]
    assert nums == sorted(nums) and (("—" not in vals) or vals.index("—") == len(nums))
    table.get_by_role("button", name="P/E").click()
    vals = [t.strip() for t in table.locator("tbody tr td:nth-child(7)").all_inner_texts()]
    nums = [float(v.replace(".", "").replace(",", ".")) for v in vals if v != "—"]
    assert nums == sorted(nums, reverse=True) and (("—" not in vals) or vals.index("—") == len(nums))


# ---------------------------------------------------------------- công cụ
def tiles(session, box_id):
    return dict(zip(session.texts(f"#{box_id} .tile .lab"), [v.split("\n")[0] for v in session.texts(f"#{box_id} .tile .val")]))


def fv(principal, monthly, rate, years):
    rm = (1 + rate) ** (1 / 12) - 1
    n = years * 12
    return principal * (1 + rm) ** n + (monthly * ((1 + rm) ** n - 1) / rm if rm else monthly * n)


def test_compound_calculator(session):
    page = session.open("cong-cu")
    t = tiles(session, "fv-tiles")
    assert t["Sau 15 năm"] == vn_money(fv(100e6, 5e6, 0.08, 15)) == "2,01 tỷ"
    assert t["Tổng tiền đã góp"] == "1,00 tỷ"
    page.fill("#fv-principal", "0"); page.fill("#fv-monthly", "2"); page.fill("#fv-rate", "6.5"); page.fill("#fv-years", "30")
    t = tiles(session, "fv-tiles")
    assert t["Sau 30 năm"] == vn_money(fv(0, 2e6, 0.065, 30)) and t["Tổng tiền đã góp"] == vn_money(2e6 * 360)
    page.fill("#fv-rate", "0")
    assert tiles(session, "fv-tiles")["Phần lãi sinh ra"] == "0 ₫"
    page.fill("#fv-years", "")                                             # ô trống không làm vỡ trang
    assert tiles(session, "fv-tiles")["Sau 0 năm"] == "0 ₫"
    page.fill("#fv-years", "500")                                          # chặn ở 60 năm
    assert "Sau 60 năm" in tiles(session, "fv-tiles")
    assert session.problems == []


def test_trade_cost_calculator(session):
    page = session.open("cong-cu")
    t = tiles(session, "trade-tiles")
    assert t == {"Lãi/lỗ sau phí và thuế": "4.787.500 ₫", "Phí môi giới hai chiều": "157.500 ₫", "Thuế bán": "55.000 ₫", "Giá bán hoà vốn": "50.201 ₫"}
    page.fill("#tr-sell", "45000")
    t = tiles(session, "trade-tiles")
    assert t["Lãi/lỗ sau phí và thuế"] == "−5.187.500 ₫" and t["Thuế bán"] == "45.000 ₫"   # lỗ vẫn nộp thuế bán
    assert "▼" in session.text("#trade-tiles .tile .dl")
    page.fill("#tr-fee", "0"); page.fill("#tr-tax", "0"); page.fill("#tr-sell", "50000")
    assert tiles(session, "trade-tiles")["Lãi/lỗ sau phí và thuế"] == "0 ₫"
    assert session.problems == []


def test_goal_calculator(session):
    page = session.open("cong-cu")
    rm = 1.08 ** (1 / 12) - 1
    need = (2000e6 - 100e6 * (1 + rm) ** 180) * rm / ((1 + rm) ** 180 - 1)
    t = tiles(session, "goal-tiles")
    assert t["Cần góp mỗi tháng"] == vn_money(need)
    assert t["Sinh lời thực sau lạm phát"] == vn_pct(1.08 / 1.035 - 1) + "/năm"
    page.fill("#go-target", "50")                                          # đã có nhiều hơn mục tiêu
    assert tiles(session, "goal-tiles")["Cần góp mỗi tháng"] == "0 ₫"
    assert session.problems == []


def test_dca_tool_matches_python(session, data):
    import pandas as pd
    from dautu.analytics import core as c
    page = session.open("cong-cu")
    ch = data["channels"]

    def expected(key, year, amount):
        idx = [min(pd.Period(m, "M").to_timestamp(how="end").normalize(), pd.Timestamp(ch["last_day"])) for m in ch["months"]]
        s = pd.Series(ch["levels"][key], index=pd.DatetimeIndex(idx), dtype=float).dropna()
        return c.dca(s, amount, start=pd.Timestamp(year - 1, 12, 31))

    want = expected("vnindex", 2021, 3e6)
    t = tiles(session, "dca-tiles")
    assert t[f'Đã góp qua {want["n"]} tháng'] == vn_money(want["invested"])
    assert t["Giá trị hiện tại"] == vn_money(want["value"]) and t["Tỷ suất hoàn vốn mỗi năm (XIRR)"] == vn_pct(want["xirr"])
    assert t["Nếu bỏ cả số tiền ngay từ đầu"] == vn_money(want["lump_value"])
    page.select_option("#dca-key", "gold"); page.select_option("#dca-year", "2018"); page.fill("#dca-amount", "10")
    want = expected("gold", 2018, 10e6)
    t = tiles(session, "dca-tiles")
    assert t[f'Đã góp qua {want["n"]} tháng'] == vn_money(want["invested"]) and t["Giá trị hiện tại"] == vn_money(want["value"])
    assert t["Tỷ suất hoàn vốn mỗi năm (XIRR)"] == vn_pct(want["xirr"])
    assert session.problems == []


# ---------------------------------------------------------------- danh mục
def test_portfolio_entry_summary_persistence_and_backup(session, data):
    page = session.open("danh-muc")
    price = [r["price"] for r in data["stocks"]["rows"] if r["symbol"] == "M02"][0]
    nav = [r["nav"] for r in data["funds"]["rows"] if r["code"] == "QMTP05"][0]
    assert "Nhập ít nhất một dòng" in page.locator("#app .empty").inner_text()
    row = page.locator("#app .boxed tbody tr").first
    row.locator('input[data-k="name"]').fill("m02")
    assert float(row.locator('input[data-k="price"]').input_value()) == price          # gõ đúng mã → giá tự điền
    row.locator('input[data-k="qty"]').fill("1000"); row.locator('input[data-k="cost"]').fill(str(price - 1000))
    page.click("#pf-add")
    row2 = page.locator("#app .boxed tbody tr").nth(1)
    row2.locator("select").select_option("Quỹ mở")
    row2.locator('input[data-k="name"]').fill("QMTP05")
    assert float(row2.locator('input[data-k="price"]').input_value()) == pytest.approx(nav)
    row2.locator('input[data-k="qty"]').fill("500"); row2.locator('input[data-k="cost"]').fill("10000")
    page.click("#pf-add")
    row3 = page.locator("#app .boxed tbody tr").nth(2)
    row3.locator("select").select_option("Vàng")
    row3.locator('input[data-k="name"]').fill("Nhẫn trơn"); row3.locator('input[data-k="qty"]').fill("2")
    row3.locator('input[data-k="cost"]').fill("90000000"); row3.locator('input[data-k="price"]').fill("100000000")

    total = 1000 * price + 500 * nav + 200e6
    cost = 1000 * (price - 1000) + 500 * 10000 + 180e6
    t = tiles(session, "pf-tiles")
    assert t["Tổng giá trị"] == vn_money(total) and t["Tổng vốn"] == vn_money(cost) and t["Lãi/lỗ"] == vn_money(total - cost)
    assert vn_pct(total / cost - 1) in session.text("#pf-tiles")
    assert "Đã lưu trên trình duyệt này" in page.locator("#app").inner_text()
    page.fill("#pf-t-0", "50"); page.fill("#pf-t-2", "30")
    assert "Tổng tỷ trọng mục tiêu đang là 80%, chưa bằng 100%" in page.locator("#app").inner_text()
    assert "không phải gợi ý mua bán" in page.locator("#app").inner_text()

    page.reload(); session.settle()                                        # tải lại: dữ liệu còn nguyên
    assert page.locator("#app .boxed tbody tr").count() == 3 and tiles(session, "pf-tiles")["Tổng giá trị"] == vn_money(total)
    assert page.locator("#pf-t-0").input_value() == "50"

    page.click("#pf-dump")
    backup = page.locator("#pf-json").input_value()
    assert len(json.loads(backup)["holdings"]) == 3
    page.click("#pf-wipe")
    assert page.locator("#pf-wipe").inner_text() == "Bấm lần nữa để xoá hết" and page.locator("#app .boxed tbody tr").count() == 3
    page.click("#pf-wipe")                                                # xác nhận lần hai mới xoá
    assert page.locator("#app .boxed tbody tr").count() == 1 and "Nhập ít nhất một dòng" in page.locator("#app .empty").inner_text()
    page.fill("#pf-json", "đây không phải bản lưu"); page.click("#pf-load")
    assert "Bản lưu không đọc được" in session.text("#pf-io-status") and page.locator("#app .boxed tbody tr").count() == 1
    page.fill("#pf-json", backup); page.click("#pf-load")
    assert session.text("#pf-io-status") == "Đã nạp 3 dòng" and tiles(session, "pf-tiles")["Tổng giá trị"] == vn_money(total)
    page.locator("#app .boxed tbody tr").nth(2).get_by_role("button", name="Xoá dòng 3").click()
    assert page.locator("#app .boxed tbody tr").count() == 2 and tiles(session, "pf-tiles")["Tổng giá trị"] == vn_money(total - 200e6)
    assert session.problems == []


def test_portfolio_ignores_malformed_saved_state(make_session):
    s = make_session()
    s.context.add_init_script("localStorage.setItem('dautu.portfolio.v1', '{\"holdings\": \"hỏng\", \"targets\": 5}')")
    page = s.open("danh-muc")
    assert s.text("#app h1") == "Danh mục của tôi" and s.problems == []
    s2 = make_session()
    s2.context.add_init_script("localStorage.setItem('dautu.portfolio.v1', 'không phải JSON')")
    s2.open("danh-muc")
    assert s2.text("#app h1") == "Danh mục của tôi" and s2.problems == []


def test_portfolio_works_when_storage_is_blocked(make_session):
    s = make_session()
    s.context.add_init_script("Object.defineProperty(window, 'localStorage', { get() { throw new Error('bị chặn'); } })")
    page = s.open("danh-muc")
    row = page.locator("#app .boxed tbody tr").first
    row.locator('input[data-k="qty"]').fill("10"); row.locator('input[data-k="price"]').fill("1000")
    assert tiles(s, "pf-tiles")["Tổng giá trị"] == "10.000 ₫"
    assert "Trình duyệt không cho lưu" in page.locator("#app").inner_text()
    assert s.problems == []


# ---------------------------------------------------------------- kiến thức, trang tĩnh, điều hướng
def test_knowledge_list_and_article(session, data):
    page = session.open("kien-thuc")
    links = page.locator("#app .alist a")
    assert links.count() == len(data["knowledge"]["articles"]) == 29
    links.nth(1).click(); session.settle()
    art = data["knowledge"]["articles"][1]
    assert session.text("#app h1") == art["title"] and page.url.endswith("#bai-" + art["slug"])
    assert page.locator("#app .prose").inner_text().strip() != "" and "Cập nhật 10/12/2026" in page.locator("#app").inner_text()
    page.locator("#app a", has_text="Kiến thức đầu tư").click(); session.settle()
    assert session.text("#app h1") == "Kiến thức đầu tư"
    assert session.problems == []


def test_navigation_links_and_history(session):
    page = session.open("tong-quan")
    group = lambda name: page.locator(".nav-group", has=page.locator("summary", has_text=name))      # noqa: E731
    for menu, label, title in [("Kênh đầu tư", "Sáu nhóm kênh", "Sáu nhóm kênh đầu tư"), ("Kênh đầu tư", "Lịch sử các kênh", "So sánh các kênh đầu tư"), ("Thị trường", "Quỹ mở", "Quỹ mở tại Việt Nam"),
                               ("Thị trường", "Lọc theo giá", "Bộ lọc cổ phiếu"), ("Công cụ", "Công cụ tính", "Công cụ tính"), (None, "Kiến thức", "Kiến thức đầu tư"), ("Công cụ", "Danh mục của tôi", "Danh mục của tôi")]:
        if menu:
            group(menu).locator("summary").click()
        page.locator(".nav a:visible", has_text=label).click(); session.settle()
        assert session.text("#app h1") == title and page.locator(".nav-group[open]").count() == 0       # chọn xong menu tự đóng
        assert page.locator(".nav-group.on").count() == (1 if menu else 0) and page.locator("#subnav").is_visible() == bool(menu)
    # Mở nhóm khác thì nhóm cũ đóng; Esc đóng và trả tiêu điểm; bấm ra ngoài cũng đóng; hàng chuyển nhanh đi được
    group("Thị trường").locator("summary").click(); group("Kênh đầu tư").locator("summary").click()
    assert page.locator(".nav-group[open]").count() == 1
    page.keyboard.press("Escape")
    assert page.locator(".nav-group[open]").count() == 0 and "Kênh đầu tư" in page.evaluate("document.activeElement.textContent")
    page.keyboard.press("Enter"); assert page.locator(".nav-group[open]").count() == 1
    page.mouse.click(1200, 700); assert page.locator(".nav-group[open]").count() == 0
    page.locator("#subnav a", has_text="Công cụ tính").click(); session.settle()
    assert session.text("#app h1") == "Công cụ tính" and session.text("#subnav [aria-current]") == "Công cụ tính"
    page.go_back(); session.settle()
    assert session.text("#app h1") == "Danh mục của tôi"
    page.locator("footer a", has_text="Trạng thái dữ liệu").click(); session.settle()
    assert session.text("#app h1") == "Trạng thái dữ liệu"
    page.locator(".hdr a.brand").click(); session.settle()
    assert session.text("#app h1").startswith("100 triệu đồng")
    assert page.evaluate("window.scrollY") == 0
    assert session.problems == []


def test_charts_are_released_when_leaving_a_view(session):
    page = session.open("cong-cu")
    assert page.evaluate("DT.charts.length") >= 2
    for name in ("kenh-dau-tu", "tong-quan", "cong-cu", "kien-thuc"):
        session.go(name)
    assert page.evaluate("DT.charts.length") == 0                          # trang Kiến thức không có biểu đồ: sổ phải rỗng
    assert page.evaluate("DT.themeListeners.length") == 0


def test_unknown_page_shows_error_with_retry(session):
    page = session.open("trang-khong-ton-tai")
    assert "Không hiển thị được trang này" in page.locator("#app .empty").inner_text()
    assert page.get_by_role("button", name="Tải lại").is_visible()
    session.go("tong-quan")
    assert session.text("#app h1").startswith("100 triệu đồng")
    assert [p for p in session.problems if not p.startswith("console")] == []


def test_status_page_reports_build_and_sources(session, data):
    page = session.open("du-lieu")
    text = page.locator("#app").inner_text()
    assert "Trang đang chạy bằng dữ liệu mẫu (mô phỏng)" in text and "Mô phỏng" in text
    assert data["build"]["build_id"] in text and "Không có cảnh báo nào trong lượt chạy này" in text
    assert page.locator("#app table tbody tr").count() == 4


def test_static_pages_work_without_the_app(session, base_url):
    page = session.page
    page.goto(f"{base_url}/kien-thuc/lai-kep.html")
    assert page.locator("h1").inner_text() == "Lãi kép là gì" and page.locator("script[src]").count() == 0
    assert page.evaluate("getComputedStyle(document.body).fontFamily").startswith('"Be Vietnam Pro"')
    page.locator(".nav-group summary", has_text="Công cụ").click()                              # menu mở được khi không có JavaScript
    page.locator(".nav a:visible", has_text="Công cụ tính").click()
    session.settle()
    assert page.url.endswith("/index.html#cong-cu") and session.text("#app h1") == "Công cụ tính"
    page.goto(f"{base_url}/mien-tru.html")
    assert "Trang không đưa ra khuyến nghị mua, bán hay nắm giữ" in page.locator("main").inner_text()
    page.goto(f"{base_url}/404.html")
    assert page.locator("h1").inner_text() == "Không tìm thấy trang"
    assert session.problems == []


def test_javascript_disabled_still_shows_content(make_session):
    s = make_session(java_script_enabled=False)
    s.page.goto(f"{s.base}/index.html")
    text = s.page.locator("main").inner_text()
    assert "Trang cần bật JavaScript" in text and "Lãi kép là gì" in text and s.page.locator("main .alist a").count() == 42


# ---------------------------------------------------------------- sự cố và an toàn
def test_data_failure_shows_retry_instead_of_blank_page(make_session):
    s = make_session()
    state = {"fail": True}

    def handler(route):
        if state["fail"]:
            route.fulfill(status=503, body="tạm hỏng")
        else:
            route.continue_()

    s.page.route("**/data/channels.json*", handler)
    s.page.goto(f"{s.base}/index.html#kenh-dau-tu")
    s.page.wait_for_selector("#app .empty")
    assert "Không hiển thị được trang này: Không tải được channels (HTTP 503)" in s.page.locator("#app .empty").inner_text()
    state["fail"] = False
    s.page.get_by_role("button", name="Tải lại").click()                    # hết sự cố: bấm tải lại là xem được
    s.settle()
    assert s.text("#app h1") == "So sánh các kênh đầu tư"
    assert all("503" in p or "channels.json" in p for p in s.problems)


def test_missing_chart_library_falls_back_to_tables(make_session):
    s = make_session()
    s.page.route("**/assets/vendor/echarts.min.js", lambda route: route.abort())
    page = s.open("tong-quan")
    assert "Thiếu thư viện biểu đồ" in page.locator(".fig .canvas").first.inner_text()
    page.get_by_role("button", name="Xem bảng số liệu").first.click()
    assert page.locator(".fig table.tbl tbody tr").count() >= 5            # số liệu vẫn xem được dạng bảng
    assert [p for p in s.problems if "echarts" not in p and "Failed to load resource" not in p] == []


def test_untrusted_text_from_data_is_never_rendered_as_html(make_session, data):
    """Tên quỹ/mã/ngành lấy từ nguồn ngoài: dù chứa thẻ HTML cũng chỉ hiện dưới dạng chữ."""
    payload = '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script>'
    funds = json.loads(json.dumps(data["funds"]))
    funds["rows"][0].update(name=payload, manager=payload)
    funds["details"][str(funds["rows"][0]["id"])]["top"][0].update(code=payload, industry=payload)
    stocks = json.loads(json.dumps(data["stocks"]))
    stocks["rows"][0].update(name=payload, sector=payload)
    channels = json.loads(json.dumps(data["channels"]))
    channels["channels"][0].update(name=payload, note=payload)
    meta = json.loads(json.dumps(data["meta"]))
    meta["notes"] = [payload]
    meta["quality"]["items"] = [{"level": "warn", "dataset": payload, "key": payload, "msg": payload}]
    s = make_session()
    def serve(body):
        return lambda route: route.fulfill(status=200, content_type="application/json", body=body)

    for name, obj in (("funds", funds), ("stocks", stocks), ("channels", channels), ("meta", meta)):
        s.page.route(f"**/data/{name}.json*", serve(json.dumps(obj)))
    code = funds["rows"][0]["code"]
    for name in ("quy-mo", f"quy-mo-{code}", "co-phieu", f'co-phieu-{stocks["rows"][0]["symbol"]}', "kenh-dau-tu", "tong-quan", "cong-cu", "du-lieu"):
        page = s.open(name)
        assert page.evaluate("window.__xss") is None, name
        assert page.locator("#app img").count() == 0 and page.locator("#app script").count() == 0, name
    page = s.open("du-lieu")
    assert payload in page.locator("#app").inner_text()                    # hiện nguyên văn dưới dạng chữ
    s.go("kenh-dau-tu")
    page.locator(".fig canvas").nth(0).hover()                             # tooltip biểu đồ cũng không dựng HTML từ dữ liệu
    assert page.evaluate("window.__xss") is None


def test_no_request_leaves_the_site(make_session, base_url):
    s = make_session()
    seen = []
    s.page.on("request", lambda r: seen.append(r.url))
    for name in ("tong-quan", "kenh-dau-tu", "quy-mo-QMCP02", "co-phieu-M02", "cong-cu", "danh-muc", "bai-lai-kep"):
        s.open(name)
    outside = [u for u in seen if not u.startswith(base_url) and not u.startswith("data:")]
    assert outside == [], f"trang gọi ra ngoài: {outside[:5]}"
    assert any("fonts/be-vietnam-pro-vietnamese" in u for u in seen)       # phông tiếng Việt tự host đã được nạp


# ---------------------------------------------------------------- giao diện tối, trợ năng
def luminance(rgb: str) -> float:
    r, g, b = [int(x) / 255 for x in re.findall(r"\d+", rgb)[:3]]
    lin = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4   # noqa: E731
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_colour_schemes_keep_text_readable(make_session, scheme):
    s = make_session(color_scheme=scheme)
    page = s.open("kenh-dau-tu")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert (luminance(bg) < 0.1) == (scheme == "dark")
    pairs = page.evaluate("""() => {
      const pick = (sel) => { const e = document.querySelector(sel); const c = getComputedStyle(e); let n = e, b = 'rgba(0, 0, 0, 0)';
        while (n && (b === 'rgba(0, 0, 0, 0)' || b === 'transparent')) { b = getComputedStyle(n).backgroundColor; n = n.parentElement; }
        return [c.color, b, sel]; };
      return ['#app h1', '#app .lede', '#app .tbl td', '#app .tbl th', '.nav a', '#app .note', 'footer.ftr p', '#app .fig figcaption .sub', '#app .up', '#app .down', '#app a.sym, #app .sym'].map(pick);
    }""")
    for fg, back, sel in pairs:
        assert contrast(fg, back) >= 4.5, f"{scheme}: {sel} chỉ đạt tương phản {contrast(fg, back):.2f}"
    s.shot(f"e2e-kenh-dau-tu-{scheme}")
    assert s.problems == []


def test_theme_change_redraws_charts(make_session):
    s = make_session(color_scheme="light")
    page = s.open("tong-quan")
    before = page.evaluate("DT.tokens().surface")
    page.emulate_media(color_scheme="dark")
    page.wait_for_timeout(300)
    after = page.evaluate("DT.tokens().surface")
    assert before != after
    opt_bg = page.evaluate("DT.charts.length")
    assert opt_bg >= 1 and s.problems == []


AXE_VIEWS = ["tong-quan", "kenh-dau-tu", "quy-mo", "quy-mo-QMCP02", "co-phieu", "co-phieu-M02", "cong-cu", "danh-muc", "kien-thuc", "bai-lai-kep", "du-lieu", "mien-tru",
             "theo-doi", "bang-gia", "tai-khoan", "lien-he", "hoi-dap", "doi-tac"]


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("name", AXE_VIEWS)
def test_accessibility_axe_wcag_aa(make_session, axe_source, name, scheme):
    s = make_session(color_scheme=scheme)
    page = s.open(name)
    page.add_script_tag(content=axe_source)
    result = page.evaluate("""async () => {
      const r = await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'best-practice'] } });
      return r.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 4).map(n => n.target.join(' ') + ' :: ' + (n.failureSummary || '').slice(0, 160)) }));
    }""")
    assert result == [], json.dumps(result, ensure_ascii=False, indent=1)


def test_keyboard_reaches_skip_link_and_controls(session):
    page = session.open("tong-quan")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip"
    box = page.locator("a.skip").bounding_box()
    assert box and box["y"] >= 0 and box["width"] > 50                     # liên kết bỏ qua hiện ra khi được chọn
    page.keyboard.press("Enter")
    for _ in range(12):
        page.keyboard.press("Tab")
    focused = page.evaluate("(() => { const e = document.activeElement; const o = getComputedStyle(e); return [e.tagName, o.outlineStyle, o.outlineWidth]; })()")
    assert focused[1] != "none" and focused[2] != "0px", f"phần tử {focused[0]} không có viền focus nhìn thấy được"


def test_every_form_control_has_a_label(session):
    for name in ("tong-quan", "quy-mo", "co-phieu", "cong-cu", "danh-muc"):
        page = session.open(name) if name == "tong-quan" else session.go(name)
        unnamed = page.evaluate("""() => Array.from(document.querySelectorAll('#app input, #app select, #app textarea, #app button')).filter(e => {
          const label = e.getAttribute('aria-label') || (e.labels && e.labels.length && e.labels[0].textContent.trim()) || e.textContent.trim() || e.getAttribute('title');
          return !label; }).map(e => e.outerHTML.slice(0, 120))""")
        assert unnamed == [], f"{name}: điều khiển thiếu nhãn {unnamed}"
        charts = page.evaluate("Array.from(document.querySelectorAll('#app .canvas[role=img]')).map(e => e.getAttribute('aria-label'))")
        assert all(charts), f"{name}: biểu đồ thiếu mô tả"


def test_screenshots_for_review(make_session):
    """Chụp lại các màn hình chính ở máy tính và điện thoại để người duyệt xem (không khẳng định gì thêm)."""
    desk = make_session()
    for name in ("tong-quan", "quy-mo", "co-phieu-M02", "danh-muc"):
        desk.open(name); desk.shot(f"e2e-{name}")
    phone = make_session(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    for name in ("tong-quan", "kenh-dau-tu", "quy-mo", "cong-cu"):
        phone.open(name); phone.shot(f"e2e-{name}-mobile")
    dark = make_session(color_scheme="dark")
    for name in ("tong-quan", "cong-cu"):
        dark.open(name); dark.shot(f"e2e-{name}-dark")


# ---------------------------------------------------------------- giao diện theo mùa và thời tiết
def test_ambient_theme_follows_season_and_never_touches_market_colors(session):
    page = session.page
    page.clock.install(time=1781085600)                                   # 10/6/2026 17:00 giờ VN: mùa mưa ở TP.HCM
    session.open("tong-quan")
    root = lambda k: page.evaluate("k => document.documentElement.getAttribute(k)", k)   # noqa: E731
    css = lambda k: page.evaluate("k => getComputedStyle(document.documentElement).getPropertyValue(k).trim()", k)  # noqa: E731
    assert root("data-season") == "mua_mua" and css("--accent") == "#003527" and css("--accent-wash") == "#e1eeec"   # màu thương hiệu giữ nguyên, mùa đổi sắc nền
    market = [css(k) for k in ("--up", "--down", "--s1", "--board", "--b-up", "--b-down")]
    chip = page.locator(".amb-chip")
    assert "Mùa mưa" in chip.inner_text() and chip.get_attribute("aria-expanded") == "false"

    chip.focus()
    page.keyboard.press("Enter")
    assert chip.get_attribute("aria-expanded") == "true" and page.locator("#amb-panel").is_visible()
    page.locator("#amb-panel input[value=hn]").check()
    assert root("data-season") == "ha" and css("--accent") == "#003527" and css("--accent-wash") == "#e2f0ee"   # Hà Nội tháng 6 là mùa hạ
    page.locator("#amb-panel input[value=dark]").check()
    assert root("data-theme") == "dark" and css("--accent") == "#8fdcb9" and css("--accent-wash") == "#132f2c"  # bộ màu tối của cùng mùa
    page.keyboard.press("Escape")
    assert page.locator("#amb-panel").is_hidden() and page.evaluate("document.activeElement.className") == "amb-chip"

    chip.click()
    page.locator("#amb-panel input[value=light]").check()
    page.locator("#amb-panel input[value=classic]").check()
    assert root("data-season") is None and css("--accent") == "#003527" and css("--accent-wash") == "#e4efe9"   # cổ điển: về màu gốc
    session.open("tong-quan")                                                       # lựa chọn được nhớ sau khi tải lại
    assert root("data-season") is None and root("data-theme") == "light"
    assert [css(k) for k in ("--up", "--down", "--s1", "--board", "--b-up", "--b-down")] == market
    assert session.problems == []


def test_preview_build_shows_only_real_numbers(browser, tmp_path):
    """Bản xem trước (--snapshot --hide-demo): không còn dữ liệu mẫu, mục cần dữ liệu bị ẩn, đường dẫn cũ vẫn có trang."""
    import functools, http.server, socketserver, threading
    from dautu import cli
    out = tmp_path / "preview"
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--out", str(out)]) == 0
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
    handler.log_message = lambda *a, **k: None
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler) as httpd:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        from tests.e2e.conftest import Session
        s = Session(browser, f"http://127.0.0.1:{httpd.server_address[1]}")
        try:
            page = s.open("tong-quan")
            body = page.locator("body").inner_text()
            assert "Dữ liệu mẫu" not in body and "mô phỏng" not in body.lower() and "Công ty mẫu" not in body
            import yaml
            from tests.e2e.fmt_vn import vn_num
            vni = yaml.safe_load(open("config/snapshot.yaml", encoding="utf-8"))["indices"][0]["last"]
            assert "Số liệu thật, đã đối chiếu" in body and f"{vni:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") in body
            snap = yaml.safe_load(open("config/snapshot.yaml", encoding="utf-8"))
            det = [r for r in snap["sessions"] if "foreign" in r]                # phiên có số khối ngoại (cột khác có thể trống)
            rows = page.locator("#sessions .fp-more table tbody tr")                     # bảng các phiên: mới nhất ở trên
            assert rows.count() == len(det)
            assert page.locator(".fp-more").get_attribute("open") is None         # bảng chi tiết gấp lại, bấm mới mở
            page.locator(".fp-more summary").click()
            first = rows.nth(0).inner_text()
            last = det[-1]
            assert last["date"][8:10] + "/" + last["date"][5:7] in first and vn_num(last["vnindex"], 2) in first
            assert ("mua ròng" if last["foreign"] > 0 else "bán ròng") + " " + vn_num(abs(last["foreign"])) + " tỷ" in first
            assert page.locator("#sessions canvas").count() >= 2                 # đường VN-Index và cột khối ngoại đã vẽ
            assert f"{last['adv']} tăng" in s.text("#session-today") and f"{last['dec']} giảm" in s.text("#session-today")
            assert "Nửa số ngân hàng trả" in s.text("#rate-hist")   # khối nào thiếu số thì không hiện
            assert page.locator("#fund-strip, #crypto-card").count() == 0 and "triệu/m²" in s.text("#realty-card").lower()
            gold = s.text("#gold")
            world = snap["gold_world"]["usd_oz"] * 37.5 / 31.1034768 * snap["usd"]["sell"]
            assert vn_num(round(world / 1e6, 1), 1) + " triệu/lượng" in gold
            assert vn_num(round((snap["gold"]["sell"] - world) / 1e6, 1), 1) in gold
            assert any(c.startswith("Vàng thế giới") for c in s.texts("#board .cell"))
            assert [a.inner_text() for a in page.locator(".nav-top").all() if a.is_visible()] == ["Tổng quan", "Kênh đầu tư", "Công cụ", "Kiến thức", "Bảng giá"]   # nhóm Thị trường trống nên ẩn
            page.locator(".nav-group summary", has_text="Kênh đầu tư").click()
            assert page.locator(".nav-panel:visible a:visible b").all_inner_texts() == ["Sáu nhóm kênh", "Tiết kiệm, tiền gửi", "Chứng khoán", "Bất động sản", "Bảo hiểm và hưu trí", "Kinh doanh", "Ngoại hối"]
            for name in ("quy-mo", "co-phieu", "kenh-dau-tu", "co-phieu-M01"):
                s.go(name)
                assert s.text("#app h1") == "Mục này mở khi có dữ liệu thật"
            s.go("cong-cu")
            assert "Ba phép tính" in s.text("#app .lede")
            # So sánh nhiều kênh: đổi ưu tiên đổi thứ tự, lưu tỷ trọng sang danh mục, danh mục nhận nhóm mới
            s.go("so-sanh-kenh")
            order = lambda: [x.split("\n")[0] for x in page.locator("#fit-out li").all_inner_texts()]
            before = order()
            assert len(before) == 12
            for k in ("safe", "exit", "cash", "ease", "legal"):
                page.fill(f"#ft-{k}", "0")
            page.fill("#ft-years", "10"); page.fill("#ft-money", "5000")
            assert order()[0] in ("Kinh doanh riêng", "Crypto") and order() != before
            assert "Ngang nhau" in s.text("#mx-tiles") and page.locator("#mx-table tbody tr").count() == 4
            page.fill('[data-k="tiet-kiem-share"]', "50")
            assert page.locator("#mx-save").is_disabled()
            page.fill('[data-k="can-ho-share"]', "15"); page.click("#mx-save"); page.click("#gia-dinh a[href='#danh-muc']"); s.settle()
            assert page.locator("#pf-t-3").input_value() == "50" and page.locator("#pf-t-5").input_value() == "15"
            page.locator("#pf-quick button", has_text="Bất động sản").click()
            r = page.locator("#app .boxed tbody tr").last
            r.locator('[data-k="price"]').fill("3000000000"); r.locator('[data-k="debt"]').fill("1000000000")
            assert "2,00 tỷ" in s.text("#pf-tiles") and "450 triệu" in s.text("#pf-health")
            s.go("danh-muc")
            assert page.locator("#app h1").is_visible()
            assert s.problems == []
        finally:
            s.close()
            httpd.shutdown()
