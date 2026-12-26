"""Quỹ mở thật cho bản dựng từ số liệu cuối ngày: lấy NAV từ Fmarket, lọc điểm lỗi, đối chiếu rồi đóng gói.

NAV do công ty quản lý quỹ công bố, Fmarket tổng hợp. Lợi nhuận ở đây tự tính từ NAV và được so với con số Fmarket
tính sẵn; quỹ nào lệch (thường vì đã chia lợi nhuận) thì để trống các chỉ số dài kỳ thay vì hiện số sai.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import median

import pandas as pd

from .analytics import core as c
from .analytics import tables as t
from .http import Fetcher, FetchError
from .sources import funds as src

SOURCE = "Fmarket tổng hợp từ công bố của các công ty quản lý quỹ"
SPIKE = 0.12            # lệch quá mức này so với trung vị 7 lần công bố quanh nó là lỗi nhập liệu
GAP = 0.015             # chênh lợi nhuận tự tính với số của Fmarket
CHECKS = {"navToLastYear": "YTD", "navTo12Months": "1Y", "navTo36Months": "3Y", "navTo60Months": "5Y"}
MIN_FUNDS, MIN_SHARE, MAX_AGE = 40, 0.85, 12


def today_vn() -> date:
    return datetime.now(timezone(timedelta(hours=7))).date()


def despike(s: pd.Series) -> tuple[pd.Series, int]:
    """Bỏ điểm NAV nhảy vọt rồi trở về ngay. Bước nhảy giữ nguyên ở mức mới không bị coi là lỗi."""
    if len(s) < 7:
        return s, 0
    mid = s.rolling(7, center=True, min_periods=4).median()
    ok = (s / mid - 1).abs() <= SPIKE
    ok.iloc[-1] = True                                  # điểm mới nhất: để bước đối chiếu với Fmarket xử lý
    return s[ok], int((~ok).sum())


def collect(f: Fetcher) -> tuple[dict, list[str]]:
    """{"funds": DataFrame, "navs": {id: Series}, "details": {id: dict}, "changes": {id: {kỳ: tỷ lệ}}}"""
    issues: list[str] = []
    data = {"funds": pd.DataFrame(), "navs": {}, "details": {}, "changes": {}}
    try:
        payload = f.request("fmarket_funds", src.BASE + "/products/filter", method="POST", json_body=src.LIST_BODY, headers=src.HEADERS)
        funds = src.parse_funds(payload)
    except FetchError as e:
        return data, [str(e)]
    data["funds"] = funds
    for r in ((payload.get("data") or {}).get("rows")) or []:
        chg = r.get("productNavChange") or {}
        data["changes"][int(r["id"])] = {k: float(chg[a]) / 100 for a, k in CHECKS.items() if chg.get(a) is not None}
    for rec in funds.to_dict("records"):
        fid = int(rec["id"])
        try:
            data["navs"][fid] = src.fetch_nav(f, fid)
        except FetchError as e:
            issues.append(f"{rec['code']}: {e}")
            continue
        if len(data["navs"][fid]) < 2:
            continue
        try:
            data["details"][fid] = src.fetch_detail(f, fid)
        except FetchError as e:
            issues.append(f"{rec['code']}, danh mục: {e}")
    return data, issues


def _mismatch(row: dict, chg: dict) -> bool:
    for k, v in chg.items():
        mine = row["ret"].get(k)
        if mine is not None and abs(mine - v) > GAP * (1 if k in ("YTD", "1Y") else 2):
            return True
    return False


def build(data: dict, rf: float, today: date | None = None) -> dict:
    today = today or today_vn()
    navs, dropped = {}, 0
    for fid, s in data["navs"].items():
        s = s[s.index <= pd.Timestamp(today)]
        navs[fid], n = despike(s)
        dropped += n
    rows = t.fund_rows(data["funds"], navs, rf, today) if len(data["funds"]) else []
    rows = [r for r in rows if len(navs[int(r["id"])]) >= 5 and (pd.Timestamp(today) - pd.Timestamp(r["nav_date"])).days <= 60]
    seen: set[str] = set()
    for r in rows:
        if r["code"] in seen:                                                   # mã trùng sẽ hỏng đường dẫn #quy-mo-<mã>
            r["code"] = f"{r['code']}-{r['id']}"
        seen.add(r["code"])
        r["off"] = _mismatch(r, data["changes"].get(int(r["id"]), {}))
        if r["off"]:
            r["ret"], r["cagr"] = {k: None for k in r["ret"]}, {k: None for k in r["cagr"]}
            for k in ("cagr_all", "vol_1y", "vol_3y", "mdd", "mdd_peak", "mdd_trough", "dd_now", "sharpe_3y", "sortino_3y", "roll_1y"):
                r[k] = None
            r["years"] = []
    rows.sort(key=lambda r: r["code"])
    series = {}
    for r in rows:
        s = navs[int(r["id"])]
        old, new = s[s.index < s.index[-1] - pd.DateOffset(years=5)], s[s.index >= s.index[-1] - pd.DateOffset(years=5)]
        w = pd.concat([x.groupby(x.index.to_period(p)).tail(1) for x, p in ((old, "M"), (new, "W-SUN")) if len(x)])   # quá 5 năm: cuối tháng, gần hơn: cuối tuần
        series[str(r["id"])] = {"t": [int(x) for x in (w.index - pd.Timestamp("1970-01-01")).days], "v": [round(float(v), 1) for v in w]}
    kinds = [k for k in ("STOCK", "BALANCED", "BOND", "MMF", "OTHER") if any(r["type"] == k for r in rows)]
    ids = {str(r["id"]) for r in rows}
    return {"funds": {"asof": max((r["nav_date"] for r in rows), default=None), "rows": rows, "source": SOURCE,
                      "details": {str(k): v for k, v in data["details"].items() if str(k) in ids},
                      "counts": {k: sum(r["type"] == k for r in rows) for k in kinds}, "listed": int(len(data["funds"])), "dropped": dropped},
            "series": series}


def check(pack: dict, today: date | None = None) -> list[str]:
    """Lý do không được dùng gói này. Rỗng = đạt."""
    today, out = today or today_vn(), []
    try:
        fu, rows = pack["funds"], pack["funds"]["rows"]
        if len(rows) < MIN_FUNDS or len(rows) < MIN_SHARE * fu["listed"]:
            out.append(f"chỉ có {len(rows)}/{fu['listed']} quỹ")
        if not fu["asof"] or not 0 <= (today - date.fromisoformat(fu["asof"])).days <= MAX_AGE:
            out.append(f"NAV mới nhất ngày {fu['asof']}")
        off = sum(bool(r["off"]) for r in rows)
        if off > max(3, 0.15 * len(rows)):
            out.append(f"{off} quỹ lệch với số Fmarket tính sẵn")
        for r in rows:
            if not r["nav"] or r["nav"] <= 0 or r["type"] not in src.TYPE_VI and r["type"] != "OTHER":
                out.append(f"{r['code']}: NAV hoặc loại quỹ không hợp lệ")
            if r["mdd"] is not None and not -1 <= r["mdd"] <= 0:
                out.append(f"{r['code']}: mức sụt giảm {r['mdd']}")
            y = r["ret"].get("1Y")
            if y is not None and not -0.8 < y < 2:
                out.append(f"{r['code']}: lợi nhuận 1 năm {y:.0%}")
            s = pack["series"].get(str(r["id"]))
            if not s or len(s["t"]) != len(s["v"]) or any(b <= a for a, b in zip(s["t"], s["t"][1:])):
                out.append(f"{r['code']}: chuỗi NAV lỗi")
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        out.append(f"gói quỹ sai cấu trúc: {e!r}")
    return out


def previous(f: Fetcher, base_url: str) -> dict | None:
    """Gói đang chạy trên website, dùng khi lượt lấy mới không đạt."""
    base = base_url.rstrip("/")
    try:
        got = [f.request("funds_prev", f"{base}/data/{n}.json", params={"t": int(datetime.now().timestamp())}) for n in ("funds", "series_funds")]
    except FetchError:
        return None
    return {"funds": got[0], "series": got[1]} if all(isinstance(x, dict) for x in got) and got[0].get("rows") else None


def groups(rows: list[dict], hist: list[dict] | None) -> dict:
    """Trung vị từng nhóm quỹ, và VN-Index cùng kỳ để so. Quỹ bị lệch số hoặc chưa đủ kỳ không tính."""
    out: dict = {"kinds": [], "vn": None}
    vn = pd.Series({pd.Timestamp(str(h["date"])): float(h["vnindex"]) for h in hist or [] if h.get("vnindex")}, dtype=float).sort_index()
    last = max((r["nav_date"] for r in rows), default=None)
    if last and len(vn):
        vn = vn[vn.index <= pd.Timestamp(last)]
        pr = c.period_returns(vn) if len(vn) > 30 else {}
        if pr.get("YTD") is not None:
            yr = next((y["ret"] for y in c.calendar_year_returns(vn) if y["year"] == int(last[:4]) - 1), None)
            out["vn"] = {"prev": None if yr is None else round(yr, 5), "asof": vn.index[-1].date().isoformat(), "ytd": round(pr["YTD"], 5), "y1": None if pr.get("1Y") is None else round(pr["1Y"], 5)}
    med = lambda xs: round(median(xs), 5) if len(xs) >= 3 else None                 # noqa: E731
    for k in ("STOCK", "BALANCED", "BOND", "MMF"):
        rs = [r for r in rows if r["type"] == k and not r["off"] and not r["stale"]]
        ytd = [r["ret"]["YTD"] for r in rs if r["ret"].get("YTD") is not None]
        if len(ytd) < 3:
            continue
        prev = [y["ret"] for r in rs for y in r["years"] if y["year"] == int(last[:4]) - 1 and not y.get("partial")]
        out["kinds"].append({"type": k, "n": len(ytd), "ytd": med(ytd), "lo": round(min(ytd), 5), "hi": round(max(ytd), 5), "prev": med(prev),
                             "y1": med([r["ret"]["1Y"] for r in rs if r["ret"].get("1Y") is not None]),
                             "y3": med([r["cagr"]["3Y"] for r in rs if r["cagr"].get("3Y") is not None]),
                             "beat": sum(y > out["vn"]["ytd"] for y in ytd) if out["vn"] else None})
    return out


def apply(packs: dict, pack: dict, hist: list[dict] | None = None) -> None:
    """Đưa quỹ thật vào bản dựng (sau khi đã ẩn dữ liệu mẫu) và mở mục Quỹ mở."""
    fu = pack["funds"]
    packs["funds.json"] = {**fu, "groups": groups(fu["rows"], hist)}
    packs["series_funds.json"] = pack["series"]
    pts = [(pd.Timestamp(str(h["date"])), h["vnindex"]) for h in hist or [] if h.get("vnindex")]
    if pts:
        packs["series_indices.json"] = {**packs.get("series_indices.json", {}),
                                        "VNINDEX": {"t": [int((d - pd.Timestamp("1970-01-01")).days) for d, _ in pts], "v": [round(float(v), 2) for _, v in pts]}}
    meta = packs["meta.json"]
    meta["hidden"] = [h for h in meta.get("hidden", []) if h != "funds"]
    meta.setdefault("counts", {})["funds"] = len(fu["rows"])
    meta.setdefault("datasets", {})["funds"] = {"asof": fu["asof"], "source": fu["source"]}
