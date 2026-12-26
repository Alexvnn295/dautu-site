"""Mục Crypto: lấy giá đóng cửa ngày (00:00 UTC, tức 7 giờ sáng Việt Nam), tính các chỉ số và kết xuất HTML.

Nguồn chính là dữ liệu thị trường công khai của Binance, đối chiếu và dự phòng bằng Coinbase; vốn hóa từ CoinGecko.
Gói lưu trữ (``data/crypto_series.json``) là dữ liệu gốc: lần dựng sau đọc lại được khi nguồn lỗi. Mọi bảng tính lại từ gói này.
"""
from __future__ import annotations

import html
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median, pstdev

import yaml

from .http import Fetcher, FetchError

FILE = "crypto.yaml"
STORE = "data/crypto_series.json"
BINANCE = "https://data-api.binance.vision/api/v3/klines"
COINBASE = "https://api.exchange.coinbase.com"
GECKO = "https://api.coingecko.com/api/v3"
DAYS, EPOCH = 1000, date(1970, 1, 1)
REFS = ("PAXG",)                    # PAXG: token bảo chứng bằng vàng, dùng đo giá vàng thế giới theo ngày
GROUPS = ("Thanh toán", "Nền tảng", "Ứng dụng")
SECTIONS = (("tong-quan-crypto", "Tổng quan"), ("bang-gia-crypto", "Bảng giá"), ("bieu-do-crypto", "Biểu đồ"), ("su-kien-crypto", "Sự kiện"),
            ("phap-ly-crypto", "Pháp lý Việt Nam"), ("rui-ro-crypto", "Rủi ro"), ("cong-cu-crypto", "Công cụ"))


def load(root: Path) -> dict | None:
    p = Path(root) / "config" / FILE
    if not p.exists():
        return None
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    date.fromisoformat(str(d["updated"]))
    src, sym = d["sources"], [c["symbol"] for c in d["coins"]]
    if len(set(sym)) != len(sym) or not {"BTC", "ETH"} <= set(sym) or any(not s.isalnum() or s != s.upper() for s in sym) or any(c["group"] not in GROUPS for c in d["coins"]):
        raise ValueError("crypto: danh sách đồng trùng mã, thiếu BTC/ETH hoặc sai nhóm")
    for k, s in src.items():
        if not s.get("name") or not str(s.get("url") or "").startswith("https://"):
            raise ValueError(f"crypto: nguồn {k} cần name và url https")
    L = d["legal"]
    used = [*L["sources"], *(x["source"] for x in [*d["events"], *L["timeline"]]), *(s for x in [*d["points"], *d["risks"], *L["rows"]] for s in x["sources"])]
    miss = sorted(set(used) - set(src))
    if miss:
        raise ValueError(f"crypto: thiếu nguồn {', '.join(miss)}")
    if any(x["mark"] not in (-1, 0, 1) for x in d["state"]) or any(not isinstance(x["date"], date) for x in d["events"]):
        raise ValueError("crypto: mark phải là −1, 0, 1 và date phải là ngày")
    return d


# ---------------------------------------------------------------- lấy số liệu
def day(d: date) -> int:
    return (d - EPOCH).days


def iso(n: int) -> str:
    return (EPOCH + timedelta(days=n)).isoformat()


def parse_binance(rows, today: int) -> tuple[dict[int, float], list[float]]:
    """Nến ngày đã khép (bỏ nến của hôm nay theo UTC) → {ngày: giá đóng cửa}, giá trị giao dịch USD 30 ngày cuối."""
    ok = [r for r in rows or [] if int(r[0]) // 86400000 < today and float(r[4]) > 0]
    return {int(r[0]) // 86400000: float(r[4]) for r in ok}, [float(r[7]) for r in ok[-30:]]


def parse_coinbase(rows, today: int) -> dict[int, float]:
    return {int(r[0]) // 86400: float(r[4]) for r in rows or [] if int(r[0]) // 86400 < today and float(r[4]) > 0}


def _solid(px: dict[int, float], end: int) -> list[float] | None:
    """Chuỗi liền mạch kết thúc đúng ngày ``end``; thiếu ngày thì chỉ giữ đoạn liền sau cùng, ngắn hơn 400 ngày thì bỏ."""
    out, n = [], end
    while n in px and len(out) < DAYS:
        out.append(px[n])
        n -= 1
    return out[::-1] if len(out) >= 400 else None


def collect(cfg: dict, f: Fetcher, now: datetime | None = None) -> tuple[dict, list[str]]:
    now = now or datetime.now(timezone.utc)
    today, end = day(now.date()), day(now.date()) - 1
    issues, series, turn, used = [], {}, {}, set()
    try:
        spot = f.request("crypto_coinbase", f"{COINBASE}/products/stats")
    except FetchError as e:
        spot = {}
        issues.append(f"Coinbase không trả bảng giá, bỏ bước đối chiếu: {e}")
    for c in cfg["coins"]:
        s, px = c["symbol"], None
        try:
            got, vol = parse_binance(f.request("crypto_binance", BINANCE, params={"symbol": f"{s}USDT", "interval": "1d", "limit": DAYS}), today)
            px = _solid(got, end)
            if px:
                turn[s] = round(sum(vol) / len(vol) / 1e6, 1)
                used.add("Binance")
        except (FetchError, ValueError, IndexError, TypeError) as e:
            issues.append(f"{s}: Binance lỗi ({e})")
        if not px and s in {k.split("-")[0] for k in spot if k.endswith("-USD")}:
            got = {}
            try:
                for i in range(4):
                    hi = now - timedelta(days=290 * i)
                    got.update(parse_coinbase(f.request("crypto_coinbase", f"{COINBASE}/products/{s}-USD/candles", params={
                        "granularity": 86400, "start": (hi - timedelta(days=290)).strftime("%Y-%m-%dT00:00:00Z"), "end": hi.strftime("%Y-%m-%dT00:00:00Z")}), today))
                px = _solid(got, end)
                if px:
                    used.add("Coinbase")
            except (FetchError, ValueError, IndexError, TypeError) as e:
                issues.append(f"{s}: Coinbase lỗi ({e})")
        if not px:
            issues.append(f"{s}: không có chuỗi giá liền mạch tới {iso(end)}, bỏ khỏi bảng")
            continue
        try:                                                                    # hai sàn lệch xa: có thể là hai đồng trùng mã, không đăng
            st = spot[f"{s}-USD"]["stats_24hour"]
            lo, hi = float(st["low"]), float(st["high"])
            if not lo * 0.85 <= px[-1] <= hi * 1.15:
                issues.append(f"{s}: giá {px[-1]} lệch với Coinbase ({lo}–{hi}), bỏ khỏi bảng")
                turn.pop(s, None)
                continue
        except (KeyError, TypeError, ValueError):
            pass
        series[s] = [float(f"{x:.6g}") for x in px]
    ref = {}
    for s in REFS:                                                               # chuỗi tham chiếu cho trang so sánh kênh, không nằm trong bảng crypto
        try:
            px = _solid(parse_binance(f.request("crypto_binance", BINANCE, params={"symbol": f"{s}USDT", "interval": "1d", "limit": DAYS}), today)[0], end)
            st = (spot.get(f"{s}-USD") or {}).get("stats_24hour")
            if px and (not st or float(st["low"]) * 0.95 <= px[-1] <= float(st["high"]) * 1.05):
                ref[s] = [float(f"{x:.6g}") for x in px]
            else:
                issues.append(f"{s}: chuỗi tham chiếu thiếu hoặc lệch, bỏ")
        except (FetchError, ValueError, IndexError, TypeError, KeyError) as e:
            issues.append(f"{s}: không lấy được chuỗi tham chiếu ({e})")
    pack = {"asof": iso(end), "source": " và ".join(sorted(used)), "series": series, "turnover": turn, "caps": {}, "global": None, "ref": ref}
    try:
        ids = {c["coingecko"]: c["symbol"] for c in cfg["coins"]}
        for r in f.request("crypto_gecko", f"{GECKO}/coins/markets", params={"vs_currency": "usd", "ids": ",".join(ids), "per_page": 100}):
            s = ids.get(r.get("id"))
            if s in series and r.get("market_cap") and abs(float(r["current_price"]) / series[s][-1] - 1) < 0.35:
                pack["caps"][s] = round(float(r["market_cap"]) / 1e9, 2)
        g = f.request("crypto_gecko", f"{GECKO}/global")["data"]
        pack["global"] = {"cap": round(g["total_market_cap"]["usd"] / 1e9, 1), "btc": round(g["market_cap_percentage"]["btc"], 1), "date": iso(int(g["updated_at"]) // 86400)}
    except (FetchError, KeyError, TypeError, ValueError, AttributeError) as e:
        issues.append(f"CoinGecko không trả vốn hóa, để trống: {e}")
    return pack, issues


def check(pack: dict | None, cfg: dict) -> list[str]:
    if not pack or not pack.get("series"):
        return ["không có chuỗi giá"]
    e, S = [], pack["series"]
    if len(S) < 0.7 * len(cfg["coins"]) or not {"BTC", "ETH"} <= set(S):
        e.append(f"chỉ có {len(S)}/{len(cfg['coins'])} đồng hoặc thiếu BTC/ETH")
    for s, v in [*S.items(), *(pack.get("ref") or {}).items()]:
        if len(v) < 400 or any(not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in v):
            e.append(f"{s}: chuỗi ngắn hoặc có giá không hợp lệ")
        elif any(not 0.2 < b / a < 5 for a, b in zip(v, v[1:])):
            e.append(f"{s}: bước nhảy giá bất thường")
    g = pack.get("global")
    if g and not (100 < g["cap"] < 50000 and 10 < g["btc"] < 95):
        e.append("vốn hóa toàn thị trường ngoài khoảng hợp lệ")
    return e


def previous(f: Fetcher, base_url: str) -> dict | None:
    try:
        p = f.request("crypto_prev", f"{base_url.rstrip('/')}/{STORE}", params={"t": int(datetime.now().timestamp())})
        return p if isinstance(p, dict) and p.get("series") else None
    except FetchError:
        return None


# ---------------------------------------------------------------- tính toán
def _vol(v: list[float]) -> float:
    return pstdev([math.log(b / a) for a, b in zip(v, v[1:])]) * math.sqrt(365)


def _drawdown(v: list[float], end: int) -> dict:
    top, ti, worst = v[0], 0, (0.0, 0, 0)
    for i, x in enumerate(v):
        if x > top:
            top, ti = x, i
        worst = min(worst, (x / top - 1, ti, i))
    at = lambda i: iso(end - len(v) + 1 + i)                                    # noqa: E731
    return {"x": round(worst[0], 4), "from": at(worst[1]), "to": at(worst[2])}


def rows(pack: dict, cfg: dict) -> list[dict]:
    asof = date.fromisoformat(pack["asof"])
    ytd = (asof - date(asof.year - 1, 12, 31)).days
    out = []
    for c in cfg["coins"]:
        v = pack["series"].get(c["symbol"])
        if not v:
            continue
        r = lambda n: round(v[-1] / v[-1 - n] - 1, 5) if len(v) > n else None   # noqa: E731
        hi = max(v)
        out.append({"symbol": c["symbol"], "name": c["name"], "group": c["group"], "about": c["about"], "price": v[-1], "cap": pack["caps"].get(c["symbol"]), "turnover": pack["turnover"].get(c["symbol"]),
                    "ret": {"1D": r(1), "7D": r(7), "30D": r(30), "YTD": r(ytd), "1Y": r(365)}, "vol": round(_vol(v[-366:]), 4), "high": hi,
                    "high_date": iso(day(asof) - len(v) + 1 + v.index(hi)), "off_high": round(v[-1] / hi - 1, 4), "drawdown": _drawdown(v, day(asof))})
    return sorted(out, key=lambda x: (x["cap"] is None, -(x["cap"] or 0)))


def usd(x: float) -> str:
    from .weekly import num
    return num(x, 0 if x >= 1000 else 2 if x >= 1 else 4)


def state(pack: dict, rs: list[dict], cfg: dict) -> list[dict]:
    """Bốn thẻ tính theo ngưỡng cố định, cộng các thẻ người soạn."""
    from .weekly import num, pct
    b = pack["series"]["BTC"]
    m50, m200 = sum(b[-50:]) / 50, sum(b[-200:]) / 200
    up = (b[-1] > m50) + (b[-1] > m200)
    n = sum(1 for r in rs if r["ret"]["30D"] > 0)
    now, usual = _vol(b[-31:]), median(_vol(b[i - 31:i]) for i in range(len(b) - 334, len(b) + 1))
    k, off = now / usual, rs[[r["symbol"] for r in rs].index("BTC")]
    side = lambda m: "trên" if b[-1] > m else "dưới"                            # noqa: E731
    return [{"name": "Xu hướng Bitcoin", "word": ("Đi xuống", "Giằng co", "Đi lên")[up], "mark": up - 1,
             "text": f"Giá {side(m50)} trung bình 50 ngày ({usd(m50)} USD) và {side(m200)} trung bình 200 ngày ({usd(m200)} USD)"},
            {"name": "Độ lan tỏa", "word": "Đa số tăng" if n >= 0.6 * len(rs) else "Đa số giảm" if n <= 0.4 * len(rs) else "Phân hóa",
             "mark": 1 if n >= 0.6 * len(rs) else -1 if n <= 0.4 * len(rs) else 0, "text": f"{n}/{len(rs)} đồng theo dõi tăng trong 30 ngày"},
            {"name": "Mức biến động", "word": "Cao" if k > 1.25 else "Thấp" if k < 0.8 else "Bình thường", "mark": -1 if k > 1.25 else 1 if k < 0.8 else 0,
             "text": f"Bitcoin 30 ngày qua dao động {num(now * 100, 0)}%/năm, mức thường thấy trong năm là {num(usual * 100, 0)}%"},
            {"name": "Khoảng cách đỉnh", "word": "Xa" if off["off_high"] < -0.4 else "Gần" if off["off_high"] > -0.2 else "Vừa", "mark": -1 if off["off_high"] < -0.4 else 1 if off["off_high"] > -0.2 else 0,
             "text": f"Bitcoin thấp hơn {pct(off['off_high'], 0).lstrip('−+')} so với giá đóng cửa cao nhất {usd(off['high'])} USD ngày {_vn(off['high_date'])}"}, *cfg["state"]]


def _vn(s: str) -> str:
    return f"{int(s[8:10])}/{int(s[5:7])}/{s[:4]}"


def summary(pack: dict, rs: list[dict], cfg: dict) -> str:
    from .weekly import _move, pct
    b = next(r for r in rs if r["symbol"] == "BTC")
    n = sum(1 for r in rs if r["ret"]["YTD"] is not None and r["ret"]["YTD"] < 0)
    y = b["ret"]["YTD"]
    return (f"Bitcoin đóng cửa ngày {_vn(pack['asof'])} ở {usd(b['price'])} USD, {_move(y)} {pct(y, 0).lstrip('−+')} từ đầu năm. "
            f"{n}/{len(rs)} đồng theo dõi thấp hơn cuối năm trước. {cfg['legal']['short']}")


def tiles(pack: dict, rs: list[dict]) -> list[dict]:
    from .weekly import num, pct
    by, g, out = {r["symbol"]: r for r in rs}, pack.get("global"), []
    for s in ("BTC", "ETH"):
        r = by[s]
        out.append({"label": r["name"], "value": usd(r["price"]), "unit": "USD", "change": f"{pct(r['ret']['1D'], 1)} trong 1 ngày", "dir": (r["ret"]["1D"] > 0) - (r["ret"]["1D"] < 0), "symbol": s})
    if g:
        out.append({"label": "Vốn hóa toàn thị trường", "value": num(g["cap"], 0), "unit": "tỷ USD", "change": f"ngày {_vn(g['date'])}", "dir": 0})
        out.append({"label": "Tỷ trọng Bitcoin", "value": num(g["btc"], 1) + "%", "unit": "", "change": "trong tổng vốn hóa", "dir": 0})
    return out


def reaction(pack: dict, d: date) -> dict | None:
    """Thay đổi của Bitcoin trong ngày sự kiện và 7 ngày sau, so với giá đóng cửa ngày trước đó."""
    b, i = pack["series"]["BTC"], day(d) - day(date.fromisoformat(pack["asof"])) - 1
    if i >= 0 or -i >= len(b):
        return None
    return {"d1": b[i] / b[i - 1] - 1, "d7": b[i + 7] / b[i - 1] - 1 if i + 7 < 0 else None}


def months(pack: dict, n: int = 12) -> list[dict]:
    b, a = pack["series"]["BTC"], date.fromisoformat(pack["asof"])
    at, out, m = (lambda d: b[day(d) - day(a) - 1]), [], a.replace(day=1)
    for _ in range(n):
        base, nxt = m - timedelta(days=1), (m + timedelta(days=32)).replace(day=1)
        out.append({"label": f"{m.month}/{m.year % 100:02d}", "chg": round(at(min(a, nxt - timedelta(days=1))) / at(base) - 1, 4)})
        m = base.replace(day=1)
    return out[::-1]


# ---------------------------------------------------------------- kết xuất
def render(cfg: dict, pack: dict, rs: list[dict]) -> str:
    from .weekly import _c, _cls, _table, num
    e = html.escape
    link = lambda k: f'<a href="{e(cfg["sources"][k]["url"])}" rel="noopener nofollow">{e(cfg["sources"][k]["name"])}</a>'          # noqa: E731
    src = lambda ks: '<p class="note">Nguồn: ' + ", ".join(map(link, ks)) + ".</p>"                                               # noqa: E731
    sec = lambda i, title, body: f'<section id="{SECTIONS[i][0]}"><h2>{title}</h2>{body}</section>'                                 # noqa: E731
    pts = lambda xs: "".join(f"<h3>{e(p['head'])}</h3><p>{e(p['text'])}</p>{src(p['sources'])}" for p in xs)                         # noqa: E731
    H = ['<nav class="re-toc" aria-label="Mục trong trang">' + "".join(f'<a href="#{i}">{t}</a>' for i, t in SECTIONS) + "</nav>"]
    H.append('<dl class="re-tiles" data-slot="tiles">' + "".join(f'<div><dt>{e(t["label"])}</dt><dd><b>{e(t["value"])}</b> {e(t["unit"])}</dd><dd class="{_cls(t["dir"])}">{e(t["change"])}</dd></div>' for t in tiles(pack, rs)) + "</dl>")
    cards = "".join(f'<li class="{ {1: "good", 0: "mid", -1: "bad"}[c["mark"]] }"><span>{e(c["name"])}</span><b>{e(c["word"])}</b><em>{e(c["text"])}</em></li>' for c in state(pack, rs, cfg))
    H.append(sec(0, "Trạng thái thị trường", f'<ul class="rv-cards">{cards}</ul><p class="note">Bốn thẻ đầu do máy tính theo ngưỡng cố định, đến hết ngày {_vn(pack["asof"])}. Các thẻ còn lại do người soạn cập nhật.</p>{pts(cfg["points"])}'))
    tbl = _table(["Đồng", "Giá (USD)", "1 ngày", "30 ngày", "Từ đầu năm", "So với đỉnh"], [[f'{e(r["name"])} ({r["symbol"]})', usd(r["price"]), _c(r["ret"]["1D"]), _c(r["ret"]["30D"]), _c(r["ret"]["YTD"]), _c(r["off_high"], 0)] for r in rs])
    H.append(sec(1, "Bảng giá", f'<div data-slot="table">{tbl}</div><p class="note">Giá đóng cửa ngày {_vn(pack["asof"])} (0 giờ UTC, tức 7 giờ sáng Việt Nam) từ dữ liệu công khai của {e(pack["source"])}. '
                 f'Đỉnh là giá đóng cửa cao nhất trong khoảng 1.000 ngày gần nhất. Vốn hóa: <a href="https://www.coingecko.com" rel="noopener nofollow">CoinGecko</a>. '
                 'Bảng không gồm stablecoin như USDT, USDC vì các đồng này neo theo đô la.</p>'))
    H.append(sec(2, "Biểu đồ", '<div data-slot="charts"><p><a href="index.html#crypto">Xem biểu đồ so sánh các đồng và lợi nhuận từng tháng của Bitcoin</a></p></div>'))
    past, nxt = [], []
    for x in sorted(cfg["events"], key=lambda x: x["date"], reverse=True):
        r = None if x.get("when") else reaction(pack, x["date"])
        react = f'<p class="rv-react">Bitcoin: <span>{_c(r["d1"])} trong ngày</span>' + (f'<span>, {_c(r["d7"])} sau 7 ngày</span>' if r["d7"] is not None else "") + "</p>" if r else ""
        (nxt if x["date"] > date.fromisoformat(pack["asof"]) else past).append(
            f'<li><div><p class="rv-when">{e(x.get("when") or _vn(x["date"].isoformat()))}</p><b>{e(x["title"])}</b><p>{e(x["text"])} {link(x["source"])}</p>{react}</div></li>')
    H.append(sec(3, "Sự kiện chi phối", (f'<h3>Sắp tới</h3><ul class="rv-events plain">{"".join(reversed(nxt))}</ul><h3>Đã qua</h3>' if nxt else "") + f'<ul class="rv-events plain">{"".join(past)}</ul>'
                 '<p class="note">Mức thay đổi so với giá đóng cửa ngày liền trước, chỉ cho biết giá đi thế nào quanh sự kiện, không chứng minh sự kiện là nguyên nhân.</p>'))
    L = cfg["legal"]
    qa = "".join(f"<h3>{e(x['q'])}</h3><p>{e(x['a'])}</p>{src(x['sources'])}" for x in L["rows"])
    tl = "".join(f'<li{" class=\"next\"" if x.get("next") else ""}><span>{e(x["when"])}</span><div><b>{e(x["title"])}</b><p>{e(x["text"])} {link(x["source"])}</p></div></li>' for x in L["timeline"])
    H.append(sec(4, "Pháp lý tại Việt Nam", f'<p>{e(L["lead"])}</p>{src(L["sources"])}{qa}<h3>Các mốc</h3><ol class="re-policy">{tl}</ol><p class="note">Soát lần cuối ngày {e(L["checked"])}. Phần này tóm tắt tin đã đăng, không phải tư vấn pháp lý.</p>'))
    w = min(rs, key=lambda r: r["drawdown"]["x"])
    b = next(r for r in rs if r["symbol"] == "BTC")["drawdown"]
    H.append(sec(5, "Rủi ro cần biết", f'<h3>Giá có thể mất phần lớn giá trị</h3><p>Trong khoảng 1.000 ngày qua, Bitcoin có lúc giảm {num(-b["x"] * 100, 0)}% từ đỉnh ({_vn(b["from"])} đến {_vn(b["to"])}). '
                 f'{e(w["name"])} giảm sâu nhất trong danh sách, {num(-w["drawdown"]["x"] * 100, 0)}%.</p>{pts(cfg["risks"])}'))
    H.append(sec(6, "Công cụ thử sức chịu rủi ro", '<div data-slot="tools"><p><a href="index.html#crypto">Mở công cụ tính mức lỗ khi giá lặp lại nhịp giảm cũ</a></p></div>'))
    H.append('<p class="note">Trang mô tả thị trường, không phải tư vấn đầu tư, không hợp tác với sàn giao dịch nào và không nhận tiền giới thiệu. Tài sản mã hóa có thể mất toàn bộ giá trị.</p>')
    return "\n".join(H)


def item(cfg: dict, pack: dict) -> dict:
    """Gói cho website: ``page`` là nội dung trang tĩnh, ``data`` là data/crypto.json, ``meta`` cho trang chủ và dải số."""
    rs = rows(pack, cfg)
    page = {"slug": "crypto", "title": "Thị trường crypto", "summary": summary(pack, rs, cfg), "updated": max(pack["asof"], str(cfg["updated"])), "html": render(cfg, pack, rs)}
    btc = next(r for r in rs if r["symbol"] == "BTC")
    return {"page": page, "data": {**page, "asof": pack["asof"], "source": pack["source"], "rows": rs, "months": months(pack), "start": {s: day(date.fromisoformat(pack["asof"])) - len(v) + 1 for s, v in pack["series"].items()}},
            "meta": {"asof": pack["asof"], "summary": page["summary"], "tiles": tiles(pack, rs), "btc": {"price": btc["price"], "chg": btc["ret"]["1D"]}},
            "pack": pack,
            "store": json.dumps(pack, ensure_ascii=False, separators=(",", ":"), allow_nan=False)}
