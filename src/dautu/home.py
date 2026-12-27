"""Gói số cho trang chủ: mỗi khối một kết luận tính từ số liệu và một hình hợp với loại số đó.

Tiêu đề khối được ghép từ số, không viết tay, nên không bao giờ lệch với biểu đồ bên dưới. Thiếu dữ liệu cho khối nào thì bỏ khối đó.
"""
from __future__ import annotations

from datetime import date
from statistics import median, quantiles

from .weekly import num, pct

SHORT = {"quy-cp": "Quỹ cổ phiếu", "quy-tp": "Quỹ trái phiếu", "gold": "Vàng thế giới", "sjc": "Vàng miếng SJC", "usd": "Đô la Mỹ", "btc": "Bitcoin",
         "deposit": "Tiết kiệm 12 tháng", "hanoi": "Căn hộ Hà Nội"}
ROUTE = {"vnindex": "danh-gia-thi-truong", "vn30": "co-phieu", "quy-cp": "quy-mo", "quy-tp": "quy-mo"}
SKIP = {"eth"}
MIN_ADV = 5.0            # tỷ đồng/phiên: mã giao dịch quá mỏng không đưa vào bảng tăng giảm


def _dm(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _ytd(refs: list[dict]) -> dict | None:
    rows = [{"key": r["key"], "name": SHORT.get(r["key"], r["name"]), "chg": r["ytd"], "asof": r["asof"], "note": r.get("note"),
             "route": ROUTE.get(r["key"]) or ("so-sanh-kenh" if r["page"] == "vang" else r["page"])}
            for r in refs if r.get("ytd") is not None and r["key"] not in SKIP]
    if len(rows) < 4:
        return None
    rows.sort(key=lambda r: -r["chg"])
    up, a, b = sum(r["chg"] > 0 for r in rows), rows[0], rows[-1]
    return {"rows": rows, "year": max(r["asof"] for r in rows)[:4],
            "text": f"Từ đầu năm, {up} trong {len(rows)} thước đo tăng. Cao nhất là {a['name'][0].lower() + a['name'][1:] if a['name'][0] != 'V' else a['name']} "
                    f"({pct(a['chg'], 1)}), thấp nhất là {b['name'] if b['key'] == 'btc' else b['name'][0].lower() + b['name'][1:]} ({pct(b['chg'], 1)})."}


def _foreign(hist: list[dict]) -> dict | None:
    m: dict[str, float] = {}
    for h in hist:
        if h.get("foreign") is not None:
            k = str(h["date"])[:7]
            m[k] = m.get(k, 0.0) + float(h["foreign"])
    rows = [{"m": k, "v": round(v)} for k, v in sorted(m.items())][-12:]
    if len(rows) < 6:
        return None
    sold, total = sum(r["v"] < 0 for r in rows), sum(r["v"] for r in rows)
    title = f"Khối ngoại bán ròng {sold} trong {len(rows)} tháng gần nhất" if sold * 2 >= len(rows) else f"Khối ngoại mua ròng {len(rows) - sold} trong {len(rows)} tháng gần nhất"
    big = max(rows, key=lambda r: abs(r["v"]))
    return {"title": title, "rows": rows, "text": f"Cộng lại {'bán' if total < 0 else 'mua'} ròng {num(abs(total))} tỷ đồng trên HOSE. "
                                                  f"Nhiều nhất là tháng {int(big['m'][5:])}/{big['m'][:4]}: {'bán' if big['v'] < 0 else 'mua'} ròng {num(abs(big['v']))} tỷ."}


def _stocks(pack: dict) -> dict | None:
    rows = [r for r in pack.get("rows") or [] if r.get("chg_1d") is not None and r.get("date") == pack.get("asof")]
    if len(rows) < 30:
        return None
    by: dict[str, list[float]] = {}
    for r in rows:
        by.setdefault(r["sector"], []).append(r["chg_1d"])
    sec = sorted(({"name": k, "n": len(v), "chg": round(median(v), 5)} for k, v in by.items() if len(v) >= 3), key=lambda x: -x["chg"])
    liquid = sorted((r for r in rows if (r.get("adv_20") or 0) >= MIN_ADV), key=lambda r: -r["chg_1d"])
    cut = lambda xs: [{"symbol": r["symbol"], "price": r["price"], "chg": round(r["chg_1d"], 5)} for r in xs]      # noqa: E731
    out = {"asof": pack["asof"], "n": len(rows), "up": cut([r for r in liquid if r["chg_1d"] > 0][:5]), "down": cut([r for r in reversed(liquid) if r["chg_1d"] < 0][:5])}
    if len(sec) >= 4:
        plus = sum(s["chg"] > 0 for s in sec)
        out["sectors"], out["sec_title"] = sec if len(sec) <= 10 else sec[:5] + sec[-5:], f"{plus} trong {len(sec)} nhóm ngành tăng"
    return out


def _funds(pack: dict) -> dict | None:
    g, rows = pack.get("groups") or {}, pack.get("rows") or []
    kinds = {k["type"]: k for k in g.get("kinds") or []}
    lanes = []
    for t, name in (("STOCK", "Cổ phiếu"), ("BALANCED", "Cân bằng"), ("BOND", "Trái phiếu")):
        if t in kinds:
            lanes.append({"name": name, "mid": kinds[t]["ytd"], "dots": [[r["code"], round(r["ret"]["YTD"], 4)] for r in rows
                          if r["type"] == t and not r.get("off") and not r.get("stale") and r["ret"].get("YTD") is not None]})
    if not lanes or not g.get("vn"):
        return None
    s = kinds.get("STOCK")
    title = f"{s['beat']} trong {s['n']} quỹ cổ phiếu hơn VN-Index" if s and s.get("beat") is not None else "Quỹ mở từ đầu năm"
    return {"title": title, "asof": pack["asof"], "lanes": lanes, "vn": g["vn"]["ytd"]}


def _crypto(data: dict, coins: dict) -> dict | None:
    btc, rows = coins["series"].get("BTC") or [], {r["symbol"]: r for r in data["rows"]}
    if len(btc) < 366 or "BTC" not in rows:
        return None
    end, b = (date.fromisoformat(coins["asof"]) - date(1970, 1, 1)).days, rows["BTC"]
    pick = sorted(rows.values(), key=lambda r: -(r.get("cap") or 0))[:5]
    return {"title": f"Bitcoin thấp hơn đỉnh {pct(abs(b['off_high']), 0).lstrip('+')}", "asof": coins["asof"], "start": end - 365, "v": [round(x) for x in btc[-366:]],
            "text": f"Đỉnh {num(b['high'])} USD ngày {_dm(b['high_date'])}.", "rows": [{"symbol": r["symbol"], "name": r["name"], "price": r["price"], "d1": r["ret"].get("1D"), "ytd": r["ret"].get("YTD")} for r in pick]}


def _realty(d: dict) -> dict:
    v, run = [x["value"] for x in d["deals"]], 0
    while run < len(v) - 1 and v[-1 - run] < v[-2 - run]:
        run += 1
    title = f"Giao dịch nhà đất giảm {run} quý liên tiếp" if run >= 2 else f"{num(v[-1])} giao dịch nhà đất trong quý"
    return {"title": title, "period": d["period"], "deals": [{"p": x["period"].replace("Quý ", ""), "v": x["value"]} for x in d["deals"]],
            "prices": [{k: x[k] for k in ("name", "price", "q", "y")} for x in d["prices"]["rows"][:4]]}


def _rates(d: dict) -> dict:
    xs = sorted(r[3] for r in d["rates"]["rows"].values())
    q1, _, q3 = quantiles(xs, n=4)
    lo, hi = int(xs[0] * 2) / 2, int(xs[-1] * 2) / 2
    bins = [{"lo": lo + i / 2, "n": sum(lo + i / 2 <= x < lo + i / 2 + 0.5 for x in xs)} for i in range(int((hi - lo) * 2) + 1)]
    top = [k for k, r in d["rates"]["rows"].items() if r[3] == xs[-1]]
    return {"title": f"Nửa số ngân hàng trả {num(q1, 1)}–{num(q3, 1)}%/năm", "date": str(d["rates"]["date"]), "n": len(xs), "bins": bins,
            "text": f"Trung vị {num(median(xs), 1)}%. Cao nhất {num(xs[-1], 1)}% ({', '.join(top[:3])}{' và ngân hàng khác' if len(top) > 3 else ''}), thấp nhất {num(xs[0], 1)}%."}


def build(packs: dict, *, refs: list[dict] | None = None, hist: list[dict] | None = None, crypto: dict | None = None,
          realty: dict | None = None, channels: dict | None = None) -> dict:
    hidden, hist = set(packs["meta.json"].get("hidden") or []), hist or []
    vn = [(str(h["date"]), float(h["vnindex"])) for h in hist if h.get("vnindex")]
    out = {"ytd": _ytd(refs or []), "foreign": _foreign(hist),
           "vnindex": {"t": [(date.fromisoformat(d) - date(1970, 1, 1)).days for d, _ in vn], "v": [round(v, 2) for _, v in vn]} if len(vn) > 60 else None,
           "stocks": None if "stocks" in hidden else _stocks(packs.get("stocks.json") or {}),
           "funds": None if "funds" in hidden else _funds(packs.get("funds.json") or {}),
           "crypto": _crypto(crypto["data"], crypto["pack"]) if crypto and crypto.get("pack") else None,
           "realty": _realty(realty) if realty else None, "rates": _rates(channels) if channels else None}
    return {k: v for k, v in out.items() if v}
