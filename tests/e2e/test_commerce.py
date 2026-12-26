"""Tính năng thương mại trên trình duyệt thật: theo dõi và cảnh báo, tìm kiếm, bảng giá, danh sách chờ, tài khoản, liên hệ."""
from __future__ import annotations

import pytest

from tests.e2e.fmt_vn import vn_num


def test_header_has_search_bell_account_and_pro(session):
    page = session.open("tong-quan")
    for sel in ("#open-search", "#bell", "#acct-btn", ".pro-btn"):
        assert page.locator(sel).is_visible(), sel
    assert page.locator("#bell .badge").is_hidden()                          # chưa có cảnh báo nào
    nav = [a.inner_text() for a in page.locator(".nav-top").all() if a.is_visible()]
    assert "Công cụ" in nav and "Bảng giá" in nav
    assert session.problems == []


def test_watchlist_add_alert_triggers_bell_and_persists(session, data):
    page = session.open("theo-doi")
    assert "0/" in session.text(".quota")
    page.locator("#watch-add").select_option("VNINDEX")
    page.locator(".add-row button[type=submit]").click()
    card = page.locator(".watch-card").first
    vn = data["market"]["indices"][0]
    assert "VN-Index" in card.inner_text() and vn_num(vn["last"], 2) in card.inner_text()
    card.locator("summary").click()
    card.locator("select").select_option("above")
    card.locator("input[type=number]").fill(str(int(vn["last"]) - 10))      # ngưỡng thấp hơn giá hiện tại → thoả
    card.locator("button[type=submit]").click()
    page.wait_for_timeout(150)
    assert page.locator("#bell .badge").inner_text() == "1"
    assert "1 cảnh báo đang thoả" in session.text(".hit-banner")
    page.reload(); session.settle()                                          # lưu trên trình duyệt: còn sau khi tải lại
    assert page.locator(".watch-card").count() == 1 and page.locator("#bell .badge").inner_text() == "1"
    page.locator("#bell").click()
    assert "VN-Index vượt lên trên" in session.text(".modal")
    page.keyboard.press("Escape")
    assert page.locator(".modal").count() == 0
    page.locator(".watch-card .btn.quiet").click()                           # bỏ theo dõi xoá cả cảnh báo
    assert page.locator(".watch-card").count() == 0 and page.locator("#bell .badge").is_hidden()
    assert session.problems == []


def test_free_plan_limit_opens_waitlist(session):
    page = session.open("theo-doi")
    added = 0
    while page.locator("#watch-add").count() and added < 5:
        page.locator(".add-row button[type=submit]").click(); added += 1
    assert page.locator(".watch-card").count() == 5
    if page.locator("#watch-add").count():
        page.locator(".add-row button[type=submit]").click()
        assert "danh sách chờ" in session.text(".modal").lower()
        assert page.locator(".watch-card").count() == 5
    assert session.problems == []


def test_search_palette_finds_and_navigates(session):
    page = session.open("tong-quan")
    page.keyboard.press("Control+k")
    assert page.locator("#search-q").is_visible() and page.evaluate("document.activeElement.id") == "search-q"
    page.keyboard.type("lai kep")
    page.wait_for_timeout(150)
    first = page.locator(".search-item").first.inner_text()
    assert "Lãi kép" in first or "Công cụ tính" in first
    page.keyboard.press("Enter")
    page.wait_for_timeout(200)
    assert page.locator(".modal").count() == 0 and page.url.split("#")[1] in ("cong-cu", "bai-lai-kep")
    page.keyboard.press("/")
    page.keyboard.type("zzzz")
    page.wait_for_timeout(150)
    assert "Không tìm thấy" in session.text(".search-list")
    assert session.problems == []


def test_pricing_toggle_and_waitlist_is_honest(session):
    page = session.open("bang-gia")
    pro = page.locator('[data-plan="pro"]')
    assert vn_num(79000) in pro.inner_text() and "/tháng" in pro.inner_text()
    page.locator('.billing button[data-int="year"]').click()
    assert vn_num(790000) in pro.inner_text() and "/năm" in pro.inner_text()
    assert "Chưa thu tiền" in session.text(".pricing")
    page.locator("#plan-pro-cta").click()
    modal = page.locator(".modal")
    assert modal.is_visible() and page.locator('.modal input[value="year"]').is_checked()
    modal.locator("button[type=submit]").click()
    # Không có máy chủ nhận biểu mẫu: phải nói thật là đăng ký chỉ hoàn tất khi người dùng tự gửi thư.
    assert "Đăng ký hoàn tất khi bạn bấm gửi thư đó" in modal.inner_text()
    assert session.problems == []


def test_contact_validates_before_sending(session):
    page = session.open("lien-he")
    page.locator(".contact-form button[type=submit]").click()
    assert "10 ký tự" in session.text(".contact-form .field-err")
    page.locator("#ct-msg").fill("Biểu đồ khối ngoại hiển thị đúng, cảm ơn.")
    page.locator("#ct-email").fill("sai-dinh-dang")
    page.locator(".contact-form button[type=submit]").click()
    assert "email" in session.text(".contact-form .field-err").lower()
    s2 = session.open("lien-he-doi-tac")
    assert s2.locator("#ct-topic").input_value() == "Hợp tác và đối tác"
    assert session.problems == []


def test_account_export_and_wipe(session):
    page = session.open("theo-doi")
    page.locator(".add-row button[type=submit]").click()
    session.go("tai-khoan")
    assert "Theo dõi" in session.text(".acct-grid") and "1/" in session.text(".acct-grid")
    page.locator("#acct-export-btn").click()
    assert '"watch"' in page.locator("#acct-export").input_value()
    page.locator("#acct-wipe").click(); page.locator("#acct-wipe").click()
    page.wait_for_timeout(150)
    assert "0/" in session.text(".acct-grid")
    assert session.problems == []


def test_faq_and_partners_render_from_content(session, site_dir):
    import json
    c = json.loads((site_dir / "data" / "commerce.json").read_text(encoding="utf-8"))
    page = session.open("hoi-dap")
    assert page.locator(".faq details").count() == len(c["faq"])
    page.locator(".faq summary").first.click()
    assert page.locator(".faq details").first.get_attribute("open") is not None
    session.go("doi-tac")
    assert page.locator(".feature").count() == len(c["partners"])
    assert session.problems == []


@pytest.mark.parametrize("name", ["tong-quan", "bang-gia", "theo-doi", "tai-khoan"])
def test_mobile_menu_and_no_overflow(make_session, name):
    s = make_session(viewport={"width": 390, "height": 844})
    page = s.open(name)
    assert page.locator(".hdr-nav").is_hidden() and page.locator("#menu-btn").is_visible()
    page.locator("#menu-btn").click()
    assert page.locator(".hdr-nav").is_visible() and page.locator("#menu-btn").get_attribute("aria-expanded") == "true"
    assert s.overflow_x() <= 1
    assert s.problems == []
