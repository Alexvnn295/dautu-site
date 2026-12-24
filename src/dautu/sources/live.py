"""Số liệu cuối ngày lấy thẳng từ API công khai, không qua báo chí. Dùng cho ``dautu snapshot-fetch``.

| Mục | Nguồn chính | Đối chiếu |
|---|---|---|
| VN-Index, VN30, HNX, UPCoM (đóng cửa) | VNDirect FInfo ``vnmarket_prices`` | DNSE Entrade (cùng ngày phải lệch ≤ 0,01 điểm) |
| Giá trị khớp lệnh HOSE | FInfo ``nmValue`` của VNINDEX (không gồm thoả thuận) | ``accumulatedVal − ptValue`` |
| Khối ngoại ròng trên HOSE | FInfo ``foreigns`` (VNINDEX, ``netVal``) | ``buyVal − sellVal`` |
| Số mã tăng/giảm/đứng giá | FInfo ``advances/declines/noChange`` (cổ phiếu trên HOSE) | — |
| Vàng miếng SJC | GiaVang.net (mã ``SJL1L10``) | Bảo Tín Minh Châu (lệch ≤ 1 triệu đồng/lượng) |
| Vàng thế giới | gold-api.com (XAU, USD/ounce) | — |
| Tỷ giá USD | Vietcombank (API chính thức) | — |

Mọi hàm ``parse_*`` là hàm thuần, kiểm thử bằng dữ liệu mẫu; hàm ``fetch_*`` mỏng gọi mạng qua ``Fetcher``.
Nguồn nào lỗi thì bỏ mục đó (không đoán); hai nguồn lệch nhau thì bỏ cột đó và ghi vào ``issues``.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from ..http import FetchError, Fetcher
from . import macro as M
from .market import ENTRADE, VND_FINFO

VN = timezone(timedelta(hours=7))
INDEX_CODES = {"VNINDEX": "vnindex", "VN30": "vn30", "HNX": "hnx", "UPCOM": "upcom"}
ENTRADE_CODES = {"VNINDEX": "VNINDEX", "VN30": "VN30", "HNX": "HNX", "UPCOM": "UPCOM"}
GOLD_API = "https://api.gold-api.com/price/XAU"
TOL_INDEX = 0.011                 # điểm
TOL_GOLD = 1_000_000              # đồng/lượng giữa hai nhà niêm yết
TOL_VALUE = 0.002                 # 0,2% giữa nmValue và accumulatedVal − ptValue


def _n(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str):
        try:
            x = float(v.replace(",", "").strip())
            return x if math.isfinite(x) else None
        except ValueError:
            return None
    return None


def today_vn() -> date:
    return datetime.now(VN).date()


CLOSE_VN = (15, 30)              # HOSE đóng cửa 15:00 (ATC 14:30–14:45, thoả thuận tới 15:00); 15:30 cho chắc


def session_closed(now: datetime | None = None) -> bool:
    n = (now or datetime.now(VN)).astimezone(VN)
    return (n.hour, n.minute) >= CLOSE_VN


def drop_open_session(snap: dict, today: date, closed: bool) -> dict:
    """Bỏ phiên hôm nay khỏi bản gốc nếu phiên chưa chốt (bản dựng trước có thể đã lưu số tạm trong phiên)."""
    from .. import snapshot
    if closed or not snap or not any(str(s["date"]) >= today.isoformat() for s in snap.get("sessions") or []):
        return snap
    kept = [s for s in snap["sessions"] if str(s["date"]) < today.isoformat()]
    if not kept:
        return snap
    base = dict(snap, sessions=kept[:-1])
    return snapshot.update(base, {"sessions": [kept[-1]], "pts": {k: 0 for k in ("VN30", "HNX", "UPCOM")}})


# ---------------------------------------------------------------- chứng khoán
def parse_finfo_prices(payload) -> dict[str, dict]:
    """``vnmarket_prices`` của một chỉ số → {ngày: {close, nm_value, acc_value, pt_value, adv, dec, unch}} (tiền tính bằng đồng)."""
    out: dict[str, dict] = {}
    for r in (payload or {}).get("data") or []:
        d, c = str(r.get("date") or "")[:10], _n(r.get("close"))
        if len(d) != 10 or not c:
            continue
        out[d] = {"close": round(c, 2), "nm_value": _n(r.get("nmValue")), "acc_value": _n(r.get("accumulatedVal")),
                  "pt_value": _n(r.get("ptValue")), "adv": _n(r.get("advances")), "dec": _n(r.get("declines")),
                  "unch": _n(r.get("noChange")), "vol": _n(r.get("accumulatedVol"))}
    return out


def parse_finfo_foreign(payload) -> dict[str, float]:
    """``foreigns`` của VNINDEX → {ngày: khối ngoại ròng (đồng)}; ``netVal`` thiếu thì lấy ``buyVal − sellVal``."""
    out: dict[str, float] = {}
    for r in (payload or {}).get("data") or []:
        d = str(r.get("tradingDate") or r.get("date") or "")[:10]
        net = _n(r.get("netVal"))
        b, s = _n(r.get("buyVal")), _n(r.get("sellVal"))
        if net is None and b is not None and s is not None:
            net = b - s
        if len(d) == 10 and net is not None:
            if b is not None and s is not None and abs((b - s) - net) > max(1e9, abs(net) * 0.01):
                continue                                            # hai trường trong cùng bản ghi không khớp nhau
            out[d] = net
    return out


def parse_entrade_closes(payload) -> dict[str, float]:
    """Entrade ``{t[], c[]}`` (epoch giây) → {ngày theo giờ Việt Nam: đóng cửa}."""
    t, c = (payload or {}).get("t") or [], (payload or {}).get("c") or []
    out = {}
    for ts, close in zip(t, c):
        x, y = _n(ts), _n(close)
        if x and y:
            out[datetime.fromtimestamp(x, VN).date().isoformat()] = round(y, 2)
    return out


def fetch_finfo_prices(f: Fetcher, code: str, since: str) -> dict[str, dict]:
    return parse_finfo_prices(f.request("live_finfo", f"{VND_FINFO}/vnmarket_prices",
                                        params={"q": f"code:{code}~date:gte:{since}", "sort": "date:asc", "size": 100}))


def fetch_finfo_foreign(f: Fetcher, since: str) -> dict[str, float]:
    return parse_finfo_foreign(f.request("live_finfo", f"{VND_FINFO}/foreigns",
                                         params={"q": f"code:VNINDEX~tradingDate:gte:{since}", "sort": "tradingDate:asc", "size": 100}))


def fetch_entrade_closes(f: Fetcher, code: str, days: int) -> dict[str, float]:
    now = int(datetime.now(timezone.utc).timestamp())
    return parse_entrade_closes(f.request("live_entrade", f"{ENTRADE}/index",
                                          params={"from": now - days * 86400, "to": now + 86400, "symbol": code, "resolution": "1D"}))


def build_sessions(prices: dict[str, dict[str, dict]], foreign: dict[str, float], checks: dict[str, dict[str, float]],
                   issues: list[str]) -> list[dict]:
    """Ghép các nguồn thành danh sách phiên theo định dạng ``snapshot.yaml``.

    ``prices`` = {mã chỉ số: parse_finfo_prices}; ``checks`` = {mã: parse_entrade_closes} để đối chiếu.
    Một chỉ số lệch nguồn đối chiếu → bỏ chỉ số đó của phiên ấy; VN-Index lệch → bỏ cả phiên.
    """
    vni = prices.get("VNINDEX") or {}
    rows = []
    for d in sorted(vni):
        rec = vni[d]
        row: dict = {"date": d}
        for code, col in INDEX_CODES.items():
            p = (prices.get(code) or {}).get(d)
            if not p or p.get("vol") == 0:      # khối lượng 0 = dòng giữ chỗ (sàn không giao dịch), không phải phiên thật
                continue
            chk = (checks.get(code) or {}).get(d)
            if chk is not None and abs(chk - p["close"]) > TOL_INDEX:
                issues.append(f"{d}: {code} lệch giữa VNDirect ({p['close']}) và DNSE ({chk}) → bỏ")
                continue
            row[col] = p["close"]
        if "vnindex" not in row:
            continue
        nm, acc, pt = rec.get("nm_value"), rec.get("acc_value"), rec.get("pt_value")
        if nm and acc and pt is not None and abs((acc - pt) - nm) <= max(nm * TOL_VALUE, 1e9):
            row["value"] = round(nm / 1e9, 2)
        elif nm or acc:
            issues.append(f"{d}: giá trị khớp lệnh không nhất quán (nmValue và tổng trừ thoả thuận) → để trống")
        if d in foreign:
            row["foreign"] = round(foreign[d] / 1e9, 2)
        if rec.get("adv") is not None and rec.get("dec") is not None and rec.get("unch") is not None:
            row.update(adv=int(rec["adv"]), dec=int(rec["dec"]), unch=int(rec["unch"]))
        rows.append(row)
    return rows


# ---------------------------------------------------------------- vàng, tỷ giá
def to_dong_per_luong(x: float | None) -> float | None:
    """Tự nhận đơn vị giá vàng trong nước: đồng/lượng, đồng/chỉ hoặc nghìn đồng/chỉ → đồng/lượng."""
    if not x:
        return None
    if x >= 2e7:
        return x                     # đồng/lượng (vd 135.500.000)
    if x >= 2e6:
        return x * 10                # đồng/chỉ (vd 13.550.000)
    if x >= 2e3:
        return x * 10_000            # nghìn đồng/chỉ (vd 13.550)
    return None


def parse_giavang_sjc(payload) -> dict | None:
    for r in (payload or {}).get("data") or []:
        if str(r.get("type_code") or r.get("type") or r.get("code") or "") == "SJL1L10":
            b, s = to_dong_per_luong(_n(r.get("buy"))), to_dong_per_luong(_n(r.get("sell")))
            if b and s:
                return {"buy": int(b), "sell": int(s)}
    return None


def parse_gold_api(payload) -> float | None:
    p = _n((payload or {}).get("price"))
    return round(p, 2) if p and 1000 <= p <= 10000 else None


def fetch_sjc(f: Fetcher, issues: list[str]) -> dict | None:
    gv = bt = None
    try:
        gv = parse_giavang_sjc(f.request("live_gold", M.GIAVANG_URL + "?codes[]=SJL1L10"))
    except FetchError as e:
        issues.append(f"GiaVang.net lỗi: {e}")
    try:
        s = M.pick_sjc(M.fetch_gold_btmc(f))
        if s:
            bt = {"buy": int(to_dong_per_luong(s["buy"] / M.CHI_PER_LUONG) or 0), "sell": int(to_dong_per_luong(s["sell"] / M.CHI_PER_LUONG) or 0)}
    except (FetchError, KeyError, TypeError) as e:
        issues.append(f"BTMC lỗi: {e}")
    if gv and bt and bt["sell"] and abs(gv["sell"] - bt["sell"]) > TOL_GOLD:
        issues.append(f"Giá SJC lệch giữa GiaVang.net ({gv['sell']:,}) và BTMC ({bt['sell']:,}) → không cập nhật vàng")
        return None
    return gv or (bt if bt and bt["sell"] else None)


def fetch_world_gold(f: Fetcher, issues: list[str]) -> float | None:
    try:
        return parse_gold_api(f.request("live_xau", GOLD_API))
    except FetchError as e:
        issues.append(f"gold-api.com lỗi: {e}")
        return None


def fetch_usd(f: Fetcher, day: str, issues: list[str]) -> dict | None:
    try:
        u = M.fetch_fx_vcb(f, day).get("USD")
    except FetchError as e:
        issues.append(f"Vietcombank lỗi: {e}")
        return None
    if u and u.get("cash") and u.get("sell"):
        return {"buy": int(u["cash"]), "sell": int(u["sell"])}
    return None


# ---------------------------------------------------------------- mốc so sánh giá vàng
MAX_REF_GAP = 4                    # ngày: lần lưu trước cũ hơn thế thì không tính thay đổi (tránh so với giá cách cả tuần)


def carry_ref(prev: dict | None, field: str, today: date) -> float | None:
    """Giá làm mốc để tính thay đổi trong ngày: giá cuối của NGÀY TRƯỚC, không phải của lần lấy trước trong cùng ngày.

    Cùng ngày → giữ mốc đã lưu (``ref``); lần lưu trước là ngày cũ hơn (≤ 4 ngày) → giá lần đó thành mốc; còn lại → không có mốc.
    """
    if not prev or not prev.get(field):
        return None
    try:
        d = date.fromisoformat(str(prev.get("date") or ""))
    except ValueError:
        return None
    if d == today:
        return prev.get("ref")
    if 0 < (today - d).days <= MAX_REF_GAP:
        return prev[field]
    return None


# ---------------------------------------------------------------- bản vá
SOURCE_LINE = ("Số liệu tự động từ API công khai: chỉ số, giá trị khớp lệnh, độ rộng và khối ngoại trên HOSE từ VNDirect FInfo "
               "(đối chiếu giá đóng cửa với DNSE Entrade); vàng SJC từ GiaVang.net (đối chiếu Bảo Tín Minh Châu); "
               "vàng thế giới từ gold-api.com; tỷ giá USD từ Vietcombank")


def build_patch(snap: dict, f: Fetcher, *, today: date | None = None, days: int = 40,
                closed: bool | None = None) -> tuple[dict, list[str]]:
    """Lấy số liệu mới và trả (bản vá cho ``snapshot.update``, danh sách vấn đề). Không ghi tệp.

    ``closed``: phiên hôm nay đã chốt chưa. Mặc định theo đồng hồ (sau 15:30 giờ VN); trong phiên, API trả số tạm thời
    của ngày hôm nay → không lấy phiên hôm nay. Khi truyền ``today`` cố định (kiểm thử) thì coi như đã chốt.
    """
    if closed is None:
        closed = today is not None or session_closed()
    today = today or today_vn()
    since = (today - timedelta(days=days)).isoformat()
    issues: list[str] = []
    patch: dict = {}

    prices, checks = {}, {}
    for code in INDEX_CODES:
        try:
            prices[code] = fetch_finfo_prices(f, code, since)
        except FetchError as e:
            issues.append(f"VNDirect {code} lỗi: {e}")
        try:
            checks[code] = fetch_entrade_closes(f, ENTRADE_CODES[code], days + 2)
        except FetchError as e:
            issues.append(f"DNSE {code} lỗi (không đối chiếu được): {e}")
    try:
        foreign = fetch_finfo_foreign(f, since)
    except FetchError as e:
        foreign = {}
        issues.append(f"VNDirect khối ngoại lỗi: {e}")
    if not checks.get("VNINDEX"):
        issues.append("Không có nguồn đối chiếu VN-Index → không cập nhật phiên")
    else:
        sessions = [r for r in build_sessions(prices, foreign, checks, issues) if r["date"] < today.isoformat() or (closed and r["date"] == today.isoformat())]
        if sessions:
            patch["sessions"] = sessions

    sjc = fetch_sjc(f, issues)
    if sjc:
        ref = carry_ref(snap.get("gold"), "sell", today)
        patch["gold"] = {**sjc, "chg_1d": int(sjc["sell"] - ref) if ref else 0, "date": today.isoformat(),
                         **({"ref": int(ref)} if ref else {})}
    xau = fetch_world_gold(f, issues)
    if xau:
        ref = carry_ref(snap.get("gold_world"), "usd_oz", today)
        patch["gold_world"] = {"usd_oz": xau, "chg_1d": round(xau - ref, 2) if ref else 0, "date": today.isoformat(),
                               **({"ref": ref} if ref else {})}
    usd = fetch_usd(f, today.isoformat(), issues)
    if usd:
        patch["usd"] = {**usd, "date": today.isoformat()}

    if patch:
        keep = [s for s in snap.get("sources") or [] if s.startswith("Tiền gửi")]
        patch["sources"] = [SOURCE_LINE + f", cập nhật {datetime.now(VN):%d/%m/%Y %H:%M}", *keep]
    return patch, issues


def pick_base(repo: dict, f: Fetcher, url: str) -> dict:
    """Chọn gốc để gộp: bản snapshot đang chạy trên website nếu hợp lệ và không cũ hơn repo, ngược lại bản trong repo.

    Mỗi lần dựng không ghi ngược vào repo, nên giá lần trước (mốc tính thay đổi giá vàng) chỉ còn ở bản đang chạy.
    """
    from .. import snapshot
    try:
        live_snap = f.request("live_base", url, params={"t": int(datetime.now(timezone.utc).timestamp())})
    except FetchError as e:
        print(f"[dautu] lưu ý: không đọc được bản đang chạy ({e}), dùng repo")
        return repo
    if not isinstance(live_snap, dict) or not live_snap.get("sessions") or not live_snap.get("indices"):
        return repo
    if snapshot.check(live_snap) or snapshot.sanity(live_snap):
        print("[dautu] lưu ý: bản đang chạy không qua kiểm tra, dùng repo")
        return repo
    if str(live_snap.get("asof", "")) < str(repo.get("asof", "")):
        return repo
    return live_snap
