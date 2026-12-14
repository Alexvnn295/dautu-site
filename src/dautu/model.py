"""Cấu trúc dữ liệu trung gian giữa bước thu thập và bước phân tích."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Dataset:
    mode: str                                   # "real" hoặc "demo"
    asof: str                                   # ngày chạy (giờ Việt Nam), ISO
    indices: dict[str, pd.DataFrame] = field(default_factory=dict)      # mã chỉ số → OHLCV
    listing: pd.DataFrame = field(default_factory=pd.DataFrame)         # symbol, name, exchange, sector
    prices: dict[str, pd.DataFrame] = field(default_factory=dict)       # mã cổ phiếu → OHLCV (đồng)
    ratios: dict[str, dict] = field(default_factory=dict)               # mã → chỉ số cơ bản
    ratios_date: str = ""
    funds: pd.DataFrame = field(default_factory=pd.DataFrame)
    navs: dict[int, pd.Series] = field(default_factory=dict)
    fund_details: dict[int, dict] = field(default_factory=dict)
    gold_spot: dict | None = None               # {name, buy, sell, updated, source} — đồng/lượng
    gold_hist: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    gold_kind: str = ""                         # "sjc" (giá trong nước) hoặc "world" (thế giới quy đổi)
    gold_sjc_log: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))  # giá bán SJC cộng dồn theo ngày
    usd_hist: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    fx_spot: dict = field(default_factory=dict)
    deposit_rates: dict[int, float] = field(default_factory=dict)       # năm → %/năm
    cpi: dict[int, float] = field(default_factory=dict)                 # năm → %
    btc_usd: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    climate: dict = field(default_factory=dict)  # dự báo thời tiết theo thành phố cho giao diện theo mùa
    health: dict = field(default_factory=dict)  # nguồn → {calls, ok, last_error}
    notes: list[str] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)               # bộ dữ liệu → nguồn đã dùng
