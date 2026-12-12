"""Phân ngành 24 nhóm kiểu Việt Nam (ngân hàng, chứng khoán, BĐS dân dụng, BĐS khu công nghiệp…).

Bảng ``config/industries.json`` lấy từ dự án dlck-vn (MIT). Thứ tự gán: (1) mã có ngoại lệ riêng theo mã cổ phiếu,
(2) mã ICB cấp 4, (3) mã ICB cấp 3 (ba chữ số đầu + "0"). Không gán được thì giữ tên ngành của nguồn.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

TABLE = Path(__file__).resolve().parents[2] / "config" / "industries.json"


@lru_cache(maxsize=4)
def load(path: str = str(TABLE)) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"names": {i["code"]: i["name_vi"] for i in d["industries"]},
            "l4": {r["icb_code"]: r["industry_code"] for r in d["icb"] if r["icb_level"] == 4},
            "l3": {r["icb_code"]: r["industry_code"] for r in d["icb"] if r["icb_level"] == 3},
            "tickers": dict(d["tickers"])}


def code_for(symbol: str, icb, table: dict | None = None) -> str | None:
    t = table or load()
    if symbol in t["tickers"]:
        return t["tickers"][symbol]
    c = str(icb or "").strip()
    if len(c) != 4 or not c.isdigit():
        return None
    return t["l4"].get(c) or t["l3"].get(c[:3] + "0")


def apply(listing: pd.DataFrame, table: dict | None = None) -> pd.DataFrame:
    """Thêm cột ``industry`` (mã nhóm) và đổi ``sector`` sang tên nhóm; mã không gán được giữ nguyên ``sector``."""
    if listing is None or listing.empty or "symbol" not in listing.columns:
        return listing
    t = table or load()
    out = listing.copy()
    icb = out["icb"] if "icb" in out.columns else pd.Series([None] * len(out), index=out.index)
    codes = [code_for(str(s), i, t) for s, i in zip(out["symbol"], icb)]
    out["industry"] = [c or "" for c in codes]
    old = out["sector"] if "sector" in out.columns else pd.Series([""] * len(out), index=out.index)
    out["sector"] = [t["names"].get(c) if c else (o or "") for c, o in zip(codes, old)]
    return out
