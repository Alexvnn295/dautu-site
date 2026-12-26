"""Hạ tầng kiểm thử giao diện: dựng bản mẫu, phục vụ qua HTTP cục bộ, mở bằng Chromium không giao diện."""
from __future__ import annotations

import contextlib
import functools
import http.server
import json
import os
import shutil
import socketserver
import threading
from pathlib import Path

import pytest

from dautu import cli

playwright_sync = pytest.importorskip("playwright.sync_api", reason="cần gói playwright cho kiểm thử giao diện")
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "e2e" / "shots"


def _chrome_path() -> str | None:
    for cand in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if cand and Path(cand).exists():
            return cand
    return None


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/e2e" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.e2e)


@pytest.fixture(scope="session")
def site_dir(tmp_path_factory) -> Path:
    if not (ROOT / "site" / "assets" / "vendor" / "echarts.min.js").exists():
        pytest.skip("chưa có thư viện giao diện: chạy `npm ci --prefix tools/vendor_build && python tools/vendor.py` trước")
    out = tmp_path_factory.mktemp("e2e") / "site"
    assert cli.main(["build", "--mode", "demo", "--out", str(out)]) == 0
    return out


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k):
        pass


@pytest.fixture(scope="session")
def base_url(site_dir):
    handler = functools.partial(_Quiet, directory=str(site_dir))
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler) as httpd:
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
        httpd.shutdown()


@pytest.fixture(scope="session")
def browser():
    with playwright_sync.sync_playwright() as p:
        kwargs = {"args": ["--no-sandbox", "--disable-background-networking", "--disable-sync", "--no-first-run",
                           "--disable-component-update", "--disable-default-apps"]}
        exe = _chrome_path()
        if exe:
            kwargs["executable_path"] = exe
        try:
            b = p.chromium.launch(**kwargs)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"không mở được trình duyệt: {exc}")
        yield b
        b.close()


class Session:
    """Một tab trình duyệt kèm sổ ghi mọi lỗi console, lỗi script và yêu cầu hỏng."""

    def __init__(self, browser, base_url: str, **ctx):
        opts = {"viewport": {"width": 1280, "height": 900}, "locale": "vi-VN", "timezone_id": "Asia/Ho_Chi_Minh"}
        opts.update(ctx)
        self.base = base_url
        self.context = browser.new_context(**opts)
        self.context.route("**/api/live*", lambda r: r.fulfill(json={}))   # máy chủ tĩnh không có Worker
        self.page = self.context.new_page()
        self.problems: list[str] = []
        self.page.on("console", lambda m: self.problems.append(f"console: {m.text}") if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.problems.append(f"script: {e}"))
        self.page.on("requestfailed", lambda r: self.problems.append(f"request: {r.url}"))
        self.page.on("response", lambda r: self.problems.append(f"http {r.status}: {r.url}") if r.status >= 400 else None)

    def open(self, name: str = "tong-quan", path: str = "index.html"):
        self.page.goto(f"{self.base}/{path}#{name}" if name else f"{self.base}/{path}")
        self.settle()
        return self.page

    def go(self, name: str):
        """Điều hướng trong ứng dụng (đổi #tên-trang) như khi người dùng bấm liên kết."""
        self.page.evaluate("h => { location.hash = h; }", "#" + name)
        self.settle()
        return self.page

    def settle(self):
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_function("() => { const a = document.getElementById('app'); return a && !a.textContent.includes('Đang tải dữ liệu'); }")
        self.page.wait_for_timeout(250)                                   # chờ biểu đồ vẽ xong khung hình đầu

    def text(self, selector: str) -> str:
        return self.page.locator(selector).first.inner_text().strip()

    def texts(self, selector: str) -> list[str]:
        return [t.strip() for t in self.page.locator(selector).all_inner_texts()]

    def overflow_x(self) -> int:
        return self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")

    def shot(self, name: str, full: bool = True):
        SHOTS.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=full)

    def close(self):
        self.context.close()


@pytest.fixture
def session(browser, base_url):
    s = Session(browser, base_url)
    yield s
    s.close()


@pytest.fixture
def make_session(browser, base_url):
    made = []

    def make(**ctx):
        s = Session(browser, base_url, **ctx)
        made.append(s)
        return s

    yield make
    for s in made:
        s.close()


@pytest.fixture(scope="session")
def data(site_dir):
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (site_dir / "data").glob("*.json")}


@pytest.fixture(scope="session")
def axe_source():
    p = ROOT / "tools" / "vendor_build" / "node_modules" / "axe-core" / "axe.min.js"
    if not p.exists():
        pytest.skip("chưa cài axe-core (chạy npm ci trong tools/vendor_build)")
    return p.read_text(encoding="utf-8")
