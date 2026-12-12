"""Bộ dữ liệu MẪU (mô phỏng) để dựng và kiểm thử website khi chưa có dữ liệu thật.

Tất cả tên mã, tên quỹ và con số ở đây là giả lập, sinh từ bộ số ngẫu nhiên có hạt giống cố định
(chạy lại cho đúng kết quả cũ). Website luôn hiện nhãn "Dữ liệu mẫu" khi dùng bộ này.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import Dataset

SECTORS = ["Ngân hàng", "Bất động sản", "Thép & vật liệu", "Bán lẻ", "Công nghệ", "Thực phẩm & đồ uống",
           "Dầu khí", "Chứng khoán", "Điện & tiện ích", "Vận tải & logistics"]
MANAGERS = ["Quản lý quỹ Mẫu A", "Quản lý quỹ Mẫu B", "Quản lý quỹ Mẫu C", "Quản lý quỹ Mẫu D"]


def _paths(rng, n_days: int, n: int, drift: np.ndarray, vol: np.ndarray, beta: np.ndarray, market: np.ndarray):
    """Lợi nhuận log ngày của ``n`` tài sản = beta × thị trường + nhiễu riêng."""
    idio = rng.normal(0.0, 1.0, (n_days, n)) * (vol / np.sqrt(252))
    return beta * market[:, None] + idio + (drift - beta * 0.08) / 252


def build(today=None, seed: int = 20261210) -> Dataset:
    rng = np.random.default_rng(seed)
    end = pd.Timestamp(today or "2026-12-10").normalize()
    days = pd.bdate_range("2012-01-02", end)
    n = len(days)

    # Thị trường: hai trạng thái (bình thường / biến động mạnh) để có các đợt sụt giảm giống thật
    regime = np.zeros(n, dtype=int)
    for i in range(1, n):
        p = 0.012 if regime[i - 1] == 0 else 0.04
        regime[i] = 1 - regime[i - 1] if rng.random() < p else regime[i - 1]
    mkt = rng.normal(0, 1, n) * np.where(regime == 0, 0.0095, 0.021) + np.where(regime == 0, 0.0006, -0.0012)
    vnindex = 350.0 * np.exp(np.cumsum(mkt))
    vol_units = rng.lognormal(20.3, 0.35, n)

    def ohlc(close: np.ndarray, volume: np.ndarray) -> pd.DataFrame:
        o = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.002, len(close)))
        hi = np.maximum(o, close) * (1 + np.abs(rng.normal(0, 0.004, len(close))))
        lo = np.minimum(o, close) * (1 - np.abs(rng.normal(0, 0.004, len(close))))
        return pd.DataFrame({"date": days[-len(close):], "open": o, "high": hi, "low": lo, "close": close,
                             "volume": np.round(volume)})

    indices = {
        "VNINDEX": ohlc(vnindex, vol_units),
        "VN30": ohlc(vnindex * 1.08 * np.exp(np.cumsum(rng.normal(0, 0.002, n))), vol_units * 0.35),
        "HNX": ohlc(vnindex * 0.16 * np.exp(np.cumsum(rng.normal(-0.0001, 0.004, n))), vol_units * 0.1),
        "UPCOM": ohlc(vnindex * 0.07 * np.exp(np.cumsum(rng.normal(-0.0001, 0.003, n))), vol_units * 0.06),
    }

    # 40 mã cổ phiếu mẫu
    ns = 40
    beta = rng.uniform(0.5, 1.5, ns)
    vol = rng.uniform(0.18, 0.42, ns)
    drift = rng.normal(0.09, 0.07, ns)
    lr = np.clip(_paths(rng, n, ns, drift, vol, beta, mkt), -0.067, 0.067)   # trong biên độ ±7% của HOSE
    p0 = rng.uniform(8_000, 90_000, ns)
    listing, prices, ratios = [], {}, {}
    for i in range(ns):
        sym = f"M{i + 1:02d}"
        start = int(rng.integers(0, n // 3)) if i % 5 == 0 else 0          # vài mã niêm yết muộn
        path = np.exp(np.cumsum(lr[start:, i]))
        raw = max(p0[i], 3_200 / path.min()) * path                            # không mã nào rơi dưới 3.200 đ
        tick = np.where(raw < 10_000, 10, np.where(raw < 50_000, 50, 100))     # bước giá kiểu HOSE
        close = np.round(raw / tick) * tick
        shares = float(rng.integers(80, 4000)) * 1e6
        prices[sym] = ohlc(close, rng.lognormal(13.5, 0.6, n - start) * (30_000 / close))
        roe = float(np.clip(rng.normal(0.14, 0.07), -0.05, 0.35))
        eps = close[-1] / float(rng.uniform(6, 24))
        listing.append({"symbol": sym, "name": f"Công ty mẫu {i + 1:02d}", "exchange": "HOSE" if i < 30 else "HNX",
                        "sector": SECTORS[i % len(SECTORS)]})
        ratios[sym] = {"pe": float(close[-1] / eps), "pb": float(rng.uniform(0.7, 4.0)), "roe": roe,
                       "roa": roe * float(rng.uniform(0.1, 0.6)), "dividend_yield": float(max(0, rng.normal(0.025, 0.02))),
                       "debt_to_equity": float(rng.uniform(0.1, 2.5)), "shares": shares, "period": "2026Q3"}

    # 24 quỹ mở mẫu
    funds, navs, details = [], {}, {}
    spec = [("STOCK", 10, 0.85, 0.05, 0.10), ("BOND", 8, 0.02, 0.012, 0.068), ("BALANCED", 6, 0.45, 0.03, 0.085)]
    fid = 100
    for kind, count, b, idio_vol, mu in spec:
        for j in range(count):
            fid += 1
            start = int(rng.integers(0, int(n * 0.65)))
            beta_f = b * float(rng.uniform(0.8, 1.15))
            lrf = beta_f * mkt[start:] + rng.normal(0, idio_vol / np.sqrt(252), n - start) + (mu - beta_f * 0.08) / 252
            nav = 10_000 * np.exp(np.cumsum(lrf))
            code = f"QM{ {'STOCK': 'CP', 'BOND': 'TP', 'BALANCED': 'CB'}[kind] }{j + 1:02d}"
            funds.append({"id": fid, "code": code, "name": f"Quỹ mẫu {code}", "type": kind,
                          "manager": MANAGERS[fid % len(MANAGERS)],
                          "mgmt_fee": float(np.round(rng.uniform(0.8, 2.0), 2)),
                          "inception": days[start].date().isoformat(), "nav": float(nav[-1]),
                          "nav_date": days[-1].date().isoformat(), "min_buy": 100_000})
            navs[fid] = pd.Series(np.round(nav, 2), index=days[start:])
            top = [{"code": f"M{int(k):02d}", "kind": "Cổ phiếu", "industry": SECTORS[int(k) % len(SECTORS)],
                    "pct": float(np.round(p, 2))}
                   for k, p in zip(rng.choice(np.arange(1, ns + 1), 6, replace=False), sorted(rng.uniform(2, 9, 6))[::-1])]
            share = {"STOCK": 92, "BOND": 4, "BALANCED": 55}[kind]
            details[fid] = {"top": top if kind != "BOND" else [],
                            "assets": [{"name": "Cổ phiếu", "pct": float(share)},
                                       {"name": "Trái phiếu & tiền gửi", "pct": float(100 - share)}],
                            "fees": [], "holdings_date": (days[-1] - pd.offsets.MonthEnd(1)).date().isoformat()}

    usd = pd.Series(20_800 * np.exp(np.cumsum(rng.normal(0.00008, 0.0012, n))), index=days)
    gold = pd.Series(42e6 * np.exp(np.cumsum(rng.normal(0.00028, 0.008, n))), index=days)
    btc_usd = pd.Series(900 * np.exp(np.cumsum(rng.normal(0.0011, 0.038, n))), index=days)
    years = range(2012, end.year + 1)
    deposit = {y: float(v) for y, v in zip(years, np.round(np.clip(rng.normal(6.2, 1.3, len(years)), 3.5, 11), 2))}
    cpi = {y: float(v) for y, v in zip(years, np.round(np.clip(rng.normal(3.4, 1.4, len(years)), 0.6, 9), 2))}

    return Dataset(
        mode="demo", asof=end.date().isoformat(), indices=indices,
        listing=pd.DataFrame(listing), prices=prices, ratios=ratios, ratios_date=end.date().isoformat(),
        funds=pd.DataFrame(funds), navs=navs, fund_details=details,
        gold_spot={"name": "Vàng miếng (mẫu)", "buy": float(gold.iloc[-1]) * 0.985, "sell": float(gold.iloc[-1]),
                   "updated": end.date().isoformat(), "source": "mô phỏng"},
        gold_hist=gold, gold_kind="sjc", usd_hist=usd,
        fx_spot={"USD": {"cash": float(usd.iloc[-1]) - 30, "transfer": float(usd.iloc[-1]), "sell": float(usd.iloc[-1]) + 340}},
        deposit_rates=deposit, cpi=cpi, btc_usd=btc_usd, health={}, notes=["Dữ liệu mẫu sinh ngẫu nhiên, không phản ánh thị trường thật."],
        sources={k: "Mô phỏng" for k in ("indices", "stocks", "ratios", "funds", "gold", "deposit", "usd", "btc")},
    )
