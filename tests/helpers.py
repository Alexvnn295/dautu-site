"""Đồ dùng chung cho bộ kiểm thử (không phải fixture): đường dẫn, bộ đọc fixture, HTTP giả."""
from __future__ import annotations

import json
from pathlib import Path

import requests

from dautu.http import Fetcher

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- HTTP giả
class FakeResponse:
    def __init__(self, status: int = 200, payload=None, text: str | None = None):
        self.status_code = status
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload)
        self.content = self.text.encode("utf-8")

    def json(self):
        if self._payload is None:
            raise ValueError("không phải JSON")
        return self._payload


class FakeSession:
    """Trả lần lượt các phần tử trong ``script``: FakeResponse hoặc ngoại lệ để ném ra."""

    def __init__(self, script):
        self.script = list(script)
        self.calls: list[dict] = []
        self.headers: dict = {}

    def request(self, method, url, **kw):
        self.calls.append({"method": method, "url": url, **kw})
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(round(seconds, 3))
        self.now += seconds


class RouteFetcher(Fetcher):
    """Bộ gọi giả theo bảng định tuyến ``{mảnh URL: payload | Exception | hàm(url, kw)}`` cho kiểm thử pipeline."""

    def __init__(self, routes: dict):
        super().__init__(sleep=lambda s: None)
        self.routes = routes
        self.seen: list[str] = []

    def request(self, source, url, **kw):
        self.seen.append(url)
        rec = {"source": source, "host": url.split("/")[2], "path": url, "method": kw.get("method", "GET"),
               "at": "", "ok": False}
        self.log.append(rec)
        for frag, answer in self.routes.items():
            if frag in url:
                if isinstance(answer, Exception):
                    rec["error"] = type(answer).__name__
                    raise answer
                rec["ok"] = True
                return answer(url, kw) if callable(answer) else answer
        rec["error"] = "không có tuyến"
        raise requests.ConnectionError(f"không có tuyến giả cho {url}")
