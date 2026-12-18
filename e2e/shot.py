"""Chụp màn hình nhanh để soát giao diện: python e2e/shot.py <hash> [--mobile] [--dark] [--full]"""
import contextlib, functools, http.server, os, socketserver, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parents[1] / "build" / "site"
OUT = Path(__file__).resolve().parent / "shots"; OUT.mkdir(exist_ok=True)


@contextlib.contextmanager
def serve(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
        httpd.shutdown()


def main():
    args = sys.argv[1:]
    hashes = [a for a in args if not a.startswith("--")] or ["tong-quan"]
    mobile, dark, full = "--mobile" in args, "--dark" in args, "--full" in args
    with serve(SITE) as base, sync_playwright() as p:
        chrome = os.environ.get("CHROME_PATH") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox", "--disable-background-networking", "--disable-sync", "--no-first-run", "--disable-component-update", "--disable-default-apps", "--disable-domain-reliability", "--disable-client-side-phishing-detection", "--no-pings", "--disable-features=OptimizationHints,MediaRouter,Translate,ChromeWhatsNewUI"])
        ctx = b.new_context(viewport={"width": 390, "height": 844} if mobile else {"width": 1280, "height": 900},
                            device_scale_factor=2 if mobile else 1, color_scheme="dark" if dark else "light", locale="vi-VN")
        page = ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        for h in hashes:
            page.goto(f"{base}/index.html#{h}")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(500)
            name = f"{h}{'-m' if mobile else ''}{'-dark' if dark else ''}.png"
            page.screenshot(path=str(OUT / name), full_page=full)
            print("saved", name, "| overflow-x:", page.evaluate("document.documentElement.scrollWidth - window.innerWidth"), "| errors:", errors[-3:])
        b.close()


if __name__ == "__main__":
    main()
