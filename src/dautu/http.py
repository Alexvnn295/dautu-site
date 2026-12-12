"""HTTP có kiểm soát: timeout, thử lại, giãn cách theo máy chủ và nhật ký từng lần gọi.

Mọi adapter nguồn dữ liệu đi qua ``Fetcher`` để (1) không dội máy chủ nguồn,
(2) ghi lại nguồn/thời điểm/kết quả cho trang "Trạng thái dữ liệu", (3) tắt hẳn mạng khi kiểm thử.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import requests

USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/126.0.0.0 Safari/537.36")
BASE_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
}


# Giãn cách và thời gian chờ riêng theo máy chủ (ghi đè mặc định của Fetcher). Căn cứ: mã ETL của dự án dlck-vn
# (MIT) đang chạy thật với các nguồn này.
# - Vietcap IQ gọi từng mã một: dlck-vn đặt giãn cách bắt buộc ít nhất 3 giây giữa hai lần gọi.
# - VNDirect FInfo trả lịch sử dài khá chậm: chờ đọc tới 60 giây.
HOST_INTERVAL: dict[str, float] = {"iq.vietcap.com.vn": 3.0}
HOST_TIMEOUT: dict[str, tuple[float, float]] = {"api-finfo.vndirect.com.vn": (8, 60)}


class FetchError(RuntimeError):
    """Không lấy được dữ liệu (mạng, mã lỗi HTTP, hoặc nội dung không phải JSON hợp lệ)."""


class Fetcher:
    """Bộ gọi HTTP dùng chung.

    - ``breaker_after``: một máy chủ lỗi liên tiếp ngần ấy lần (mạng, quá hạn, 403/429/5xx) thì bị ngắt mạch,
      các lần gọi sau tới máy chủ đó thất bại ngay. Tránh treo cả lượt chạy khi nguồn chặn IP ngoài Việt Nam.
    - ``budget_seconds``: tổng thời gian cho phép của cả lượt thu thập; hết thì mọi lần gọi thất bại ngay.
    - ``host_interval`` / ``host_timeout``: giãn cách tối thiểu và thời gian chờ riêng cho từng máy chủ
      (mặc định lấy ``HOST_INTERVAL`` / ``HOST_TIMEOUT``; truyền ``{}`` để bỏ).
    """

    def __init__(self, *, offline: bool = False, min_interval: float = 0.4,
                 timeout: tuple[float, float] = (8, 20), retries: int = 2, sleep=time.sleep,
                 breaker_after: int = 3, budget_seconds: float | None = None, clock=time.monotonic,
                 host_interval: dict[str, float] | None = None,
                 host_timeout: dict[str, tuple[float, float]] | None = None):
        self.offline = offline
        self.min_interval = min_interval
        self.timeout = timeout
        self.host_interval = dict(HOST_INTERVAL if host_interval is None else host_interval)
        self.host_timeout = dict(HOST_TIMEOUT if host_timeout is None else host_timeout)
        self.retries = retries
        self.breaker_after = breaker_after
        self.log: list[dict] = []
        self._sleep = sleep
        self._clock = clock
        self._deadline = clock() + budget_seconds if budget_seconds else None
        self._last: dict[str, float] = {}
        self._fails: dict[str, int] = {}
        self._sessions: dict[str, requests.Session] = {}

    def tripped(self) -> list[str]:
        """Các máy chủ đã bị ngắt mạch trong lượt chạy này."""
        return sorted(h for h, n in self._fails.items() if n >= self.breaker_after)

    def session(self, host: str) -> requests.Session:
        if host not in self._sessions:
            s = requests.Session()
            s.headers.update(BASE_HEADERS)
            self._sessions[host] = s
        return self._sessions[host]

    def _throttle(self, host: str) -> None:
        gap = max(self.min_interval, self.host_interval.get(host, 0.0))
        wait = gap - (self._clock() - self._last.get(host, 0.0))
        if wait > 0:
            self._sleep(wait)
        self._last[host] = self._clock()

    def request(self, source: str, url: str, *, method: str = "GET", params: dict | None = None,
                json_body: Any = None, data: Any = None, headers: dict | None = None,
                expect_json: bool = True) -> Any:
        """Gọi một URL, trả JSON đã phân tích (hoặc text). Lỗi → ``FetchError``; mọi lần gọi đều vào ``self.log``."""
        host = urlsplit(url).netloc
        rec = {"source": source, "host": host, "path": urlsplit(url).path, "method": method,
               "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ok": False}
        self.log.append(rec)
        if self.offline:
            rec["error"] = "offline"
            raise FetchError(f"{source}: đang ở chế độ không mạng")
        if self._fails.get(host, 0) >= self.breaker_after:
            rec["error"] = "đã ngắt mạch"
            raise FetchError(f"{source}: bỏ qua {host} vì đã lỗi {self.breaker_after} lần liên tiếp")
        if self._deadline is not None and self._clock() >= self._deadline:
            rec["error"] = "hết thời gian"
            raise FetchError(f"{source}: đã hết thời gian dành cho lượt thu thập")
        last_err = "unknown"
        attempts = self.retries + 1
        attempt = 0
        while attempt < attempts:
            self._throttle(host)
            t0 = self._clock()
            try:
                resp = self.session(host).request(method, url, params=params, json=json_body, data=data,
                                                  headers=headers,
                                                  timeout=self.host_timeout.get(host, self.timeout))
                rec.update(status=resp.status_code, ms=int((self._clock() - t0) * 1000),
                           bytes=len(resp.content), attempts=attempt + 1)
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_err = f"HTTP {resp.status_code}"
                elif resp.status_code >= 400:
                    rec["error"] = f"HTTP {resp.status_code}"
                    if resp.status_code in (401, 403):          # bị chặn: tính vào ngắt mạch, không thử lại
                        self._fails[host] = self._fails.get(host, 0) + 1
                    raise FetchError(f"{source}: HTTP {resp.status_code} tại {host}")
                else:
                    if not expect_json:
                        rec["ok"] = True
                        self._fails[host] = 0
                        return resp.text
                    try:
                        payload = resp.json()
                    except (ValueError, json.JSONDecodeError):
                        rec["error"] = "không phải JSON"
                        raise FetchError(f"{source}: phản hồi không phải JSON tại {host}") from None
                    rec["ok"] = True
                    self._fails[host] = 0
                    return payload
            except requests.Timeout as exc:
                last_err = type(exc).__name__
                rec.update(ms=int((self._clock() - t0) * 1000), attempts=attempt + 1)
                attempts = min(attempts, 2)                     # máy chủ treo: chỉ thử lại một lần
            except requests.RequestException as exc:
                last_err = type(exc).__name__
                rec.update(ms=int((self._clock() - t0) * 1000), attempts=attempt + 1)
            attempt += 1
            if attempt < attempts:
                self._sleep(1.5 * attempt ** 2)
        rec["error"] = last_err
        self._fails[host] = self._fails.get(host, 0) + 1
        raise FetchError(f"{source}: {last_err} tại {host} sau {attempt} lần thử")

    def health(self) -> dict[str, dict]:
        """Tổng hợp nhật ký theo nguồn: số lần gọi, số lần thành công, lỗi gần nhất."""
        out: dict[str, dict] = {}
        for r in self.log:
            h = out.setdefault(r["source"], {"calls": 0, "ok": 0, "host": r["host"], "last_error": None, "ms": 0})
            h["calls"] += 1
            h["ok"] += int(r["ok"])
            h["ms"] += r.get("ms", 0)
            if not r["ok"]:
                h["last_error"] = r.get("error")
        return out
