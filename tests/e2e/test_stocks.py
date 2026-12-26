"""Trang Cổ phiếu với gói dữ liệu đúng hình dạng thật (số mô phỏng): thẻ con, theo dõi, so sánh, chi tiết."""
import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stocks_fixture import TODAY, StockServer  # noqa: E402
from dautu import cli, stocks_live as sl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k):
        pass


@pytest.fixture(scope="module")
def url(tmp_path_factory, browser):
    if not (ROOT / "site/assets/vendor/echarts.min.js").exists():
        pytest.skip("chưa có thư viện giao diện")
    d = tmp_path_factory.mktemp("stocks")
    watch = sl.load_watchlist(ROOT)
    data, _ = sl.collect(watch, StockServer(watch), today=TODAY)
    (d / "p.json").write_text(json.dumps(sl.build(watch, data, 0.068)), encoding="utf-8")
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--stocks", str(d / "p.json"), "--out", str(d / "site")]) == 0
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(d / "site"))) as httpd:
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{httpd.server_address[1]}/"
        httpd.shutdown()


@pytest.fixture(params=[(1280, 900), (390, 844)], ids=["desktop", "mobile"])
def page(browser, request):
    ctx = browser.new_context(viewport={"width": request.param[0], "height": request.param[1]})
    ctx.route("**/api/live*", lambda r: r.fulfill(json={}))   # máy chủ tĩnh không có Worker
    p = ctx.new_page()
    p.errors = []
    p.on("pageerror", lambda e: p.errors.append(str(e)))
    p.on("console", lambda m: p.errors.append(m.text) if m.type == "error" else None)
    yield p
    ctx.close()


@pytest.mark.parametrize("route,h1", [("co-phieu", "Bộ lọc cổ phiếu"), ("co-phieu-ban-do", "Bản đồ nhiệt cổ phiếu"), ("co-phieu-nganh", "Cổ phiếu theo ngành"),
                                      ("co-phieu-so-sanh", "So sánh cổ phiếu"), ("co-phieu-FPT", "FPT")])
def test_routes_render_without_errors_or_overflow(url, page, route, h1):
    page.goto(url + "#" + route)
    page.wait_for_function("t => (document.querySelector('#app h1')||{}).textContent === t", arg=h1)
    page.wait_for_timeout(400)
    assert page.errors == []
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    if route in ("co-phieu-ban-do", "co-phieu-so-sanh", "co-phieu-FPT"):
        assert page.locator(".fig canvas").count() >= 1


def test_watch_from_table_filter_and_watch_page(url, page):
    page.goto(url + "#co-phieu")
    page.fill("#st-q", "FPT")
    page.click("button.star[aria-label='Theo dõi FPT']")
    page.fill("#st-q", "")
    page.click(".chip:has-text('Tôi theo dõi')")
    assert page.locator("#app tbody tr").count() == 1 and page.locator("#app tbody a.sym").inner_text() == "FPT"
    page.click(".chip:has-text('Rổ VN30')")
    assert page.locator("#app p[aria-live]").inner_text().startswith("30/")
    page.goto(url + "#theo-doi")
    page.wait_for_selector(".watch-card a[href='#co-phieu-FPT']")
    assert page.errors == []
