"""Quỹ mở: danh sách, lịch sử NAV và danh mục nắm giữ từ API công khai của Fmarket.

NAV và thông tin quỹ là thông tin các công ty quản lý quỹ công bố định kỳ; Fmarket là nơi tổng hợp.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from ..http import Fetcher

BASE = "https://api.fmarket.vn/res"
HEADERS = {"Content-Type": "application/json", "Origin": "https://fmarket.vn", "Referer": "https://fmarket.vn/"}
TYPE_VI = {"STOCK": "Cổ phiếu", "BOND": "Trái phiếu", "BALANCED": "Cân bằng", "MMF": "Thị trường tiền tệ"}


LIST_BODY = {"types": ["NEW_FUND", "TRADING_FUND"], "issuerIds": [], "sortOrder": "DESC", "sortField": "navTo6Months", "page": 1, "pageSize": 500,
             "isIpo": False, "fundAssetTypes": [], "bondRemainPeriods": [], "searchField": "", "isBuyByReward": False, "thirdAppIds": []}
VN_TZ = timezone(timedelta(hours=7))


def _ms_to_date(v) -> str | None:
    """Epoch mili-giây → ngày theo giờ Việt Nam (mốc 00:00 giờ VN là 17:00 UTC hôm trước)."""
    try:
        return datetime.fromtimestamp(float(v) / 1000, tz=VN_TZ).date().isoformat() if v else None
    except (TypeError, ValueError, OSError):
        return None


def _classify(row: dict) -> str:
    """Nhóm quỹ: STOCK / BOND / BALANCED / MMF / OTHER, suy từ mã loại hoặc tên loại của Fmarket."""
    t = row.get("dataFundAssetType") or {}
    code = str(t.get("code") or row.get("fundAssetType") or "").upper()
    name = str(t.get("name") or "").lower()
    for key in ("STOCK", "BOND", "BALANCED", "MMF"):
        if key in code:
            return key
    if "cổ phiếu" in name:
        return "STOCK"
    if "trái phiếu" in name:
        return "BOND"
    if "cân bằng" in name:
        return "BALANCED"
    if "tiền tệ" in name:
        return "MMF"
    return "OTHER"


def parse_funds(payload) -> pd.DataFrame:
    """Danh sách quỹ từ ``/products/filter``."""
    rows = (((payload or {}).get("data") or {}).get("rows")) or []
    out = []
    for r in rows:
        if not isinstance(r, dict) or r.get("id") is None:
            continue
        owner = r.get("owner") or {}
        chg = r.get("productNavChange") or {}
        out.append({
            "id": int(r["id"]),
            "code": str(r.get("shortName") or r.get("code") or r["id"]).strip().upper(),
            "name": str(r.get("name") or "").strip(),
            "type": _classify(r),
            "manager": str(owner.get("shortName") or owner.get("name") or "").strip(),
            "mgmt_fee": r.get("managementFee"),
            "inception": first if (first := _ms_to_date(r.get("firstIssueAt"))) and first > "2000" else None,      # Fmarket để 0 khi chưa có ngày
            "nav": r.get("nav"),
            "nav_date": _ms_to_date(chg.get("updateAt")),
            "min_buy": r.get("buyMinValue"),
        })
    df = pd.DataFrame(out, columns=["id", "code", "name", "type", "manager", "mgmt_fee", "inception",
                                    "nav", "nav_date", "min_buy"])
    return df.drop_duplicates("id").sort_values("code").reset_index(drop=True)


def fetch_funds(f: Fetcher) -> pd.DataFrame:
    return parse_funds(f.request("fmarket_funds", BASE + "/products/filter", method="POST",
                                 json_body=LIST_BODY, headers=HEADERS))


def parse_nav(payload) -> pd.Series:
    """Lịch sử NAV/chứng chỉ quỹ từ ``get-nav-history`` → Series ngày → NAV."""
    rows = (payload or {}).get("data") or []
    dates, vals = [], []
    for r in rows:
        if isinstance(r, dict) and r.get("navDate") and r.get("nav") is not None:
            dates.append(r["navDate"])
            vals.append(r["nav"])
    s = pd.Series(pd.to_numeric(pd.Series(vals), errors="coerce").to_numpy(),
                  index=pd.to_datetime(pd.Series(dates), errors="coerce"))
    s = s[s.index.notna() & (s > 0)]
    return s[~s.index.duplicated(keep="last")].sort_index().astype(float)


def fetch_nav(f: Fetcher, fund_id: int) -> pd.Series:
    body = {"isAllData": 1, "productId": int(fund_id), "fromDate": None,
            "toDate": datetime.now(timezone.utc).strftime("%Y%m%d")}
    return parse_nav(f.request("fmarket_nav", BASE + "/product/get-nav-history", method="POST",
                               json_body=body, headers=HEADERS))


def parse_detail(payload) -> dict:
    """Danh mục nắm giữ lớn nhất, phân bổ tài sản và biểu phí từ ``/products/{id}``."""
    d = (payload or {}).get("data") or {}
    top = []
    for key, kind in (("productTopHoldingList", "Cổ phiếu"), ("productTopHoldingBondList", "Trái phiếu")):
        for h in d.get(key) or []:
            if h.get("stockCode") and h.get("netAssetPercent") is not None:
                top.append({"code": str(h["stockCode"]), "kind": kind, "industry": h.get("industry") or "",
                            "pct": float(h["netAssetPercent"])})
    top.sort(key=lambda x: -x["pct"])
    assets = [{"name": (a.get("assetType") or {}).get("name") or "", "pct": float(a["assetPercent"])}
              for a in d.get("productAssetHoldingList") or [] if a.get("assetPercent") is not None]
    fees = []
    for fee in d.get("productFeeList") or []:
        if fee.get("fee") is None:
            continue
        fees.append({"type": str(fee.get("type") or ""), "fee": float(fee["fee"]),
                     "from": fee.get("beginVolume"), "to": fee.get("endVolume"),
                     "unit": str(fee.get("feeUnitType") or "")})
    return {"top": top[:10], "assets": assets, "fees": fees,
            "holdings_date": _ms_to_date((d.get("productTopHoldingList") or [{}])[0].get("updateAt"))
            if d.get("productTopHoldingList") else None}


def fetch_detail(f: Fetcher, fund_id: int) -> dict:
    return parse_detail(f.request("fmarket_detail", f"{BASE}/products/{int(fund_id)}", headers=HEADERS))
