"""Máy chủ giả cho danh mục cổ phiếu: trả dữ liệu MÔ PHỎNG theo đúng hình dạng của các API thật (22–24/12/2026)."""
from __future__ import annotations

import datetime as dt
import re

import numpy as np
import pandas as pd

from dautu.http import FetchError

TODAY = dt.date(2026, 12, 24)
DAYS = pd.bdate_range("2021-12-20", TODAY)


def path(code: str) -> np.ndarray:
    rng = np.random.default_rng(sum(ord(ch) * 31 ** i for i, ch in enumerate(code)))
    lr = np.clip(rng.normal(0.0002, 0.018, len(DAYS)), -0.066, 0.066)
    return np.round(rng.uniform(12, 80) * np.exp(np.cumsum(lr) - np.cumsum(lr)[-1]), 2)          # nghìn đồng


class StockServer:
    def __init__(self, watch, fail=(), bad_price=(), no_finfo_history=False):
        self.watch, self.fail, self.bad, self.no_hist = watch, set(fail), set(bad_price), no_finfo_history
        self.calls: list[str] = []

    def request(self, source, url, params=None, **kw):
        p = params or {}
        self.calls.append(url)
        for frag in self.fail:
            if frag in url:
                raise FetchError(f"{source}: giả lập lỗi {frag}")
        if url.endswith("symbols.json"):
            icb = ["8355", "8633", "1757", "9537", "5379", "7535", "0533", "8777"]
            return [{"symbol": s, "companyName": f"Công ty thử {s}", "exchange": "HSX" if i % 9 else "HNX", "sector": "x",
                     "icbCode": icb[i % 8], "vn30": False} for i, s in enumerate(self.watch["codes"]) if s not in self.watch["names"]]
        if url.endswith("ratios.json"):
            return {"generatedAt": "2026-12-19", "ratios": [{"symbol": s, "period": "2026Q3", "roe": 0.05 + (i % 20) / 100, "roa": 0.02,
                                                             "debtToEquity": 1.2, "shares": 1e9} for i, s in enumerate(self.watch["codes"])]}
        if "/ohlcs/" in url:
            v = path(p["symbol"]) * (1.3 if p["symbol"] in self.bad else 1.0)
            if url.endswith("/index"):
                v = v * 20
            t = [int(dt.datetime(d.year, d.month, d.day, 9, tzinfo=dt.timezone(dt.timedelta(hours=7))).timestamp()) for d in DAYS]
            return {"t": t, "o": list(v), "h": list(v), "l": list(v), "c": list(v), "v": [1_000_000 + i % 7 * 90_000 for i in range(len(v))]}
        q = p.get("q", "")
        codes = re.search(r"code:([A-Z0-9,]+)", q).group(1).split(",")
        gte = re.search(r"ate:gte:([\d-]+)", q).group(1)
        lte = (re.search(r"ate:lte:([\d-]+)", q) or [None, "2099-01-01"])[1]
        days = [(i, d.date().isoformat()) for i, d in enumerate(DAYS) if gte <= d.date().isoformat() <= lte]
        rows = []
        if "stock_prices" in url:
            if "fields" not in p and self.no_hist:
                raise FetchError("giả lập: không có lịch sử FInfo")
            rows = [{"code": s, "date": d, "adOpen": v, "adHigh": v, "adLow": v, "adClose": v, "nmVolume": 1e6}
                    for s in codes for v0 in [path(s)] for i, d in days for v in [float(v0[i])]]
        elif url.endswith("/ratios"):
            for s in codes:
                for i, d in days[:-1]:                                    # chỉ số định giá chậm một ngày so với giá
                    k = path(s)[i]
                    rows += [{"code": s, "itemCode": c, "value": v, "reportDate": d} for c, v in
                             (("51003", k * 1e12), ("51006", k / 4), ("51012", k / 20), ("51033", 1 / k))]
        elif url.endswith("/foreigns"):
            rows = [{"code": s, "tradingDate": d, "netVal": (i % 5 - 2) * 3e9, "buyVal": 2e10 + (i % 5 - 2) * 3e9, "sellVal": 2e10} for s in codes for i, d in days]
        n = int(p.get("size", 1000))
        k = int(p.get("page", 1))
        return {"data": rows[(k - 1) * n:k * n], "totalPages": max(1, -(-len(rows) // n))}
