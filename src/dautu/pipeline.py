"""Thu thập dữ liệu thật (có dự phòng theo nguồn) và dựng các gói JSON cho website.

Nguyên tắc: một nguồn hỏng không làm hỏng cả lượt chạy — bộ dữ liệu nào thiếu thì trang hiện
"chưa có dữ liệu", không bao giờ điền số ước đoán.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .analytics import core as c
from .analytics import tables as t
from . import industries
from .http import Fetcher
from .model import Dataset
from .sources import funds as src_funds
from .sources import macro as src_macro
from .sources import market as src_market
from .sources import weather as src_weather

ROOT = Path(__file__).resolve().parents[2]
INDEX_NAMES = {"VNINDEX": "VN-Index", "VN30": "VN30", "HNX": "HNX-Index", "UPCOM": "UPCoM-Index"}
CHANNEL_META = {
    "vnindex": {"name": "Cổ phiếu (VN-Index)", "kind": "Cổ phiếu", "slot": 1,
                "note": "Chỉ số giá, chưa cộng cổ tức tiền mặt."},
    "fund_stock": {"name": "Quỹ cổ phiếu (bình quân)", "kind": "Quỹ mở", "slot": 2,
                   "note": "Bình quân đều các quỹ cổ phiếu đang hoạt động; đã trừ phí quản lý."},
    "fund_bond": {"name": "Quỹ trái phiếu (bình quân)", "kind": "Quỹ mở", "slot": 3,
                  "note": "Bình quân đều các quỹ trái phiếu đang hoạt động; đã trừ phí quản lý."},
    "gold": {"name": "Vàng", "kind": "Vàng", "slot": 4, "note": ""},
    "deposit": {"name": "Tiền gửi ngân hàng", "kind": "Tiền gửi", "slot": 5,
                "note": "Gửi và tái tục theo lãi suất tiền gửi bình quân từng năm; năm chưa có số liệu dùng mức gần nhất."},
    "usd": {"name": "Giữ đô la Mỹ", "kind": "Ngoại tệ", "slot": 6, "note": "Chỉ tính biến động tỷ giá, không có lãi."},
    "btc": {"name": "Bitcoin", "kind": "Tài sản số", "slot": 7, "note": "Giá BTC/USDT quy đổi theo tỷ giá USD/VND."},
}


def load_config(root: Path = ROOT) -> dict:
    cfg = yaml.safe_load((root / "config" / "site.yaml").read_text(encoding="utf-8"))
    cfg["reference"] = yaml.safe_load((root / "config" / "reference.yaml").read_text(encoding="utf-8"))
    return cfg


def _series(df: pd.DataFrame) -> pd.Series:
    return c.clean(pd.Series(df["close"].to_numpy(), index=pd.DatetimeIndex(df["date"])))


def _fix_scale(df: pd.DataFrame) -> pd.DataFrame:
    """Giá cổ phiếu phải tính bằng đồng. Nguồn trả nghìn đồng (trung vị < 1000) thì nhân 1000."""
    if len(df) and float(df["close"].median()) < 1000:
        df = df.copy()
        df[["open", "high", "low", "close"]] *= 1000.0
    return df


def collect_real(cfg: dict, f: Fetcher, prev_store: Path | None = None) -> Dataset:
    """Gọi các nguồn thật theo thứ tự ưu tiên; ghi lại nguồn đã dùng cho từng bộ dữ liệu."""
    u = cfg["universe"]
    ds = Dataset(mode="real", asof=src_macro.now_vn_date())

    def attempt(label, fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except Exception as exc:  # noqa: BLE001 — mọi lỗi nguồn đều chỉ ghi nhận rồi đi tiếp
            ds.notes.append(f"{label}: {type(exc).__name__}: {str(exc)[:160]}")
            return None

    # 1) Chỉ số
    got = attempt("Chỉ số (Vietcap)", src_market.fetch_vci_ohlc, f, u["indices"], u["index_bars"]) or {}
    ds.indices = {k: v for k, v in got.items() if len(v) > 30}
    if ds.indices:
        ds.sources["indices"] = "Vietcap"
    for key in u["indices"]:
        if key in ds.indices:
            continue
        for label, source, fn in (("DNSE Entrade", "DNSE Entrade", src_market.fetch_entrade_ohlc),
                                  ("VNDirect dchart", "VNDirect", src_market.fetch_vnd_ohlc),
                                  ("VNDirect FInfo", "VNDirect", src_market.fetch_vnd_finfo_ohlc)):
            df = attempt(f"Chỉ số {key} ({label})", fn, f, key, 365 * 27, True)
            if df is not None and len(df) > 30:
                ds.indices[key] = df
                ds.sources.setdefault("indices", source)
                break

    # 2) Danh mục mã + rổ theo dõi
    listing = attempt("Danh mục mã (GitHub)", src_market.fetch_symbols_json, f)
    vci_list = attempt("Danh mục mã (Vietcap)", src_market.fetch_vci_listing, f)
    if listing is None or listing.empty:
        listing = vci_list.assign(sector="") if vci_list is not None and len(vci_list) else pd.DataFrame(
            columns=["symbol", "name", "exchange", "sector"])
    ds.listing = industries.apply(listing)
    universe = attempt("Rổ cổ phiếu (Vietcap)", src_market.fetch_vci_group, f, u["group"]) or []
    if not universe and "vn30" in listing.columns:
        universe = sorted(listing.loc[listing["vn30"], "symbol"])
        ds.notes.append("Không lấy được rổ %s; tạm dùng rổ VN30." % u["group"])
    universe = [s for s in dict.fromkeys([*universe, *u.get("extra", [])]) if len(s) == 3][: u["max_stocks"]]

    # 3) Giá cổ phiếu
    for i in range(0, len(universe), 10):
        chunk = universe[i:i + 10]
        got = attempt(f"Giá cổ phiếu (Vietcap) {chunk[0]}…", src_market.fetch_vci_ohlc, f, chunk, u["history_bars"]) or {}
        ds.prices.update({k: _fix_scale(v) for k, v in got.items() if len(v) > 30})
    if ds.prices:
        ds.sources["stocks"] = "Vietcap"
    for label, source, fn in (("DNSE Entrade", "DNSE Entrade", src_market.fetch_entrade_ohlc),
                              ("VNDirect FInfo", "VNDirect", src_market.fetch_vnd_finfo_ohlc)):
        missing = [s for s in universe if s not in ds.prices]
        for sym in missing[:60]:                              # từng mã một nên chỉ cứu tối đa 60 mã mỗi nguồn
            df = attempt(f"Giá {sym} ({label})", fn, f, sym, 365 * 5 + 30, False)
            if df is not None and len(df) > 30:
                ds.prices[sym] = _fix_scale(df)
                ds.sources.setdefault("stocks", source)

    # 4) Quỹ mở
    funds = attempt("Danh sách quỹ (Fmarket)", src_funds.fetch_funds, f)
    if funds is not None and len(funds):
        ds.funds = funds
        ds.sources["funds"] = "Fmarket"
        for fid in funds["id"]:
            nav = attempt(f"NAV quỹ {fid}", src_funds.fetch_nav, f, int(fid))
            if nav is not None and len(nav) > 1:
                ds.navs[int(fid)] = nav
            det = attempt(f"Danh mục quỹ {fid}", src_funds.fetch_detail, f, int(fid))
            if det:
                ds.fund_details[int(fid)] = det

    # 5) Tỷ giá, vàng, lãi suất, lạm phát, bitcoin
    ds.fx_spot = attempt("Tỷ giá (Vietcombank)", src_macro.fetch_fx_vcb, f, ds.asof) or {}
    usd = attempt("USD/VND (Yahoo)", src_macro.fetch_yahoo, f, "VND=X")
    if usd is not None and len(usd) > 200:
        ds.usd_hist = usd[(usd > 10_000) & (usd < 60_000)]
        ds.sources["usd"] = "Yahoo Finance"
    for label, fn, name in (("Giá vàng (BTMC)", src_macro.fetch_gold_btmc, "Bảo Tín Minh Châu"),
                            ("Giá vàng (GiaVang.net)", src_macro.fetch_gold_giavang, "GiaVang.net")):
        items = attempt(label, fn, f)
        sjc = src_macro.pick_sjc(items) if items else None
        if sjc:
            ds.gold_spot = {**sjc, "source": name}
            break
    xau = attempt("Vàng thế giới (Yahoo)", src_macro.fetch_yahoo, f, "GC=F")
    if xau is not None and len(xau) > 200 and len(ds.usd_hist) > 200:
        ds.gold_hist = t.gold_vnd_from_world(xau, ds.usd_hist)
        ds.gold_kind = "world"
        ds.sources["gold"] = "Yahoo Finance (vàng thế giới quy đổi)"
    ds.deposit_rates = attempt("Lãi suất tiền gửi (World Bank)", src_macro.fetch_worldbank, f, src_macro.WB_DEPOSIT_RATE) or {}
    ds.cpi = attempt("Lạm phát (World Bank)", src_macro.fetch_worldbank, f, src_macro.WB_CPI) or {}
    if ds.deposit_rates:
        ds.sources["deposit"] = "World Bank Open Data (CC BY 4.0)"
    if cfg["features"].get("btc"):
        btc = attempt("Bitcoin (Binance)", src_macro.fetch_btc, f)
        if btc is not None and len(btc) > 200:
            ds.btc_usd = btc
            ds.sources["btc"] = "Binance"

    ds.climate = attempt("Thời tiết (MET Norway)", src_weather.fetch, f) or {}

    # 6) Chỉ số cơ bản (gọi sau cùng vì nhiều lượt gọi nhất và ít quan trọng nhất)
    got = attempt("Chỉ số cơ bản (GitHub)", src_market.fetch_ratios_json, f)
    if got:
        ds.ratios_date, ds.ratios = got
        ds.sources["ratios"] = "Vietcap qua bộ dữ liệu vnstock-js"
    ok = fail = 0
    for sym in list(ds.prices)[: u["max_stocks"]]:
        r = attempt(f"Chỉ số {sym} (Vietcap)", src_market.fetch_vci_ratios, f, sym)
        if r:
            keep = ("pe", "pb", "eps", "bvps", "market_cap", "period")
            ds.ratios.setdefault(sym, {}).update({k: v for k, v in r.items() if k in keep})
            ok += 1
        else:
            fail += 1
            if ok == 0 and fail >= 5:
                break   # 5 mã đầu đều hỏng → nguồn không dùng được, khỏi gọi tiếp

    _merge_store(ds, prev_store)
    ds.health = f.health()
    for host in f.tripped():
        ds.notes.insert(0, f"Máy chủ {host} lỗi liên tiếp nên bị bỏ qua trong lượt này.")
    return ds


def _merge_store(ds: Dataset, prev_store: Path | None) -> None:
    """Chuỗi không truy hồi được (giá vàng SJC niêm yết) được cộng dồn mỗi ngày từ lượt chạy trước."""
    hist = pd.Series(dtype=float)
    if prev_store and (prev_store / "gold_sjc.csv").exists():
        old = pd.read_csv(prev_store / "gold_sjc.csv", parse_dates=["date"])
        hist = pd.Series(old["sell"].to_numpy(), index=pd.DatetimeIndex(old["date"]))
    if ds.gold_spot:
        hist.loc[pd.Timestamp(ds.asof)] = float(ds.gold_spot["sell"])
    ds.gold_sjc_log = c.clean(hist)
    if len(ds.gold_sjc_log) >= 250 * 3:                  # đủ 3 năm thì dùng giá trong nước cho so sánh kênh
        ds.gold_hist, ds.gold_kind = ds.gold_sjc_log, "sjc"


# ------------------------------------------------------------------ phân tích → gói JSON
def _weekly(s: pd.Series) -> pd.Series:
    """Quan sát cuối mỗi tuần (giữ nguyên ngày quan sát) — đủ cho biểu đồ dài hạn, nhẹ hơn 5 lần."""
    if s.empty:
        return s
    key = s.index.to_period("W-SUN")
    last = pd.Series(s.index, index=s.index).groupby(key).last()
    return s.loc[pd.DatetimeIndex(last.to_numpy())]


EPOCH = pd.Timestamp("1970-01-01")


def _pack(s: pd.Series, nd: int = 2) -> dict:
    """Chuỗi gọn cho biểu đồ: ``t`` = số ngày kể từ 1970-01-01, ``v`` = giá trị."""
    vals = [round(float(v), nd) for v in s.to_numpy()]
    return {"t": [int(x) for x in (s.index - EPOCH).days], "v": [int(v) if nd == 0 else v for v in vals]}


def _pack_split(s: pd.Series, daily_tail: int, nd: int = 2) -> dict:
    """Phần xa lấy theo tuần, ``daily_tail`` phiên gần nhất giữ theo ngày."""
    if len(s) <= daily_tail:
        return {"w": {"t": [], "v": []}, "d": _pack(s, nd)}
    return {"w": _pack(_weekly(s.iloc[:-daily_tail]), nd), "d": _pack(s.iloc[-daily_tail:], nd)}


def risk_free(ds: Dataset, cfg: dict) -> tuple[float, str]:
    now = cfg["reference"].get("deposit_now") or {}
    if ds.mode == "real" and now.get("rate_12m"):
        return float(now["rate_12m"]) / 100.0, f"{now['label']} — {now['source']}"
    if ds.deposit_rates:
        y = max(ds.deposit_rates)
        return ds.deposit_rates[y] / 100.0, f"Lãi suất tiền gửi bình quân năm {y}"
    return float(cfg["analysis"]["risk_free_fallback"]), "Giả định khi chưa có số liệu lãi suất"


def analyze(ds: Dataset, cfg: dict) -> dict[str, dict]:
    """Tính toàn bộ chỉ số và trả về ``{tên tệp: nội dung}`` cho thư mục ``data/`` của website."""
    rf, rf_note = risk_free(ds, cfg)
    today = pd.Timestamp(ds.asof)
    out: dict[str, dict] = {}

    # Chỉ số thị trường
    idx_rows, idx_series = [], {}
    for key, df in ds.indices.items():
        s = _series(df)
        if len(s) < 30:
            continue
        sm = c.summary(s, rf_annual=rf)
        year = s.iloc[-252:]
        idx_rows.append(t._round_tree({
            "key": key, "name": INDEX_NAMES.get(key, key), "last": sm["price"], "date": sm["last"],
            "chg_1d": float(s.iloc[-1] / s.iloc[-2] - 1), "pts_1d": float(s.iloc[-1] - s.iloc[-2]),
            "ret": sm["ret"], "cagr": sm["cagr"], "vol_1y": sm["vol_1y"],
            "hi_52w": float(year.max()), "lo_52w": float(year.min()), "pos_52w": c.range_position(s),
            "dd_now": sm["mdd"]["current"], "mdd": sm["mdd"]["mdd"], "mdd_peak": sm["mdd"]["peak"],
            "mdd_trough": sm["mdd"]["trough"], "first": sm["first"],
            "years": c.calendar_year_returns(s)[-12:],
        }))
        idx_series[key] = _pack_split(s, 500)
    bench = _series(ds.indices["VNINDEX"]) if "VNINDEX" in ds.indices else None

    # Cổ phiếu
    stock_rows = t.stock_rows(ds.listing, ds.prices, ds.ratios, bench, rf)
    stock_series = {}
    for sym, df in ds.prices.items():
        s = _series(df)
        if len(s) >= 30:
            stock_series[sym] = _pack_split(s, 250, 0)
    out["stocks.json"] = {"asof": max((r["date"] for r in stock_rows), default=None), "rows": stock_rows,
                          "ratios_date": ds.ratios_date, "source": ds.sources.get("stocks"),
                          "ratios_source": ds.sources.get("ratios")}
    out["series_stocks.json"] = stock_series

    # Quỹ mở
    fund_rows = t.fund_rows(ds.funds, ds.navs, rf, today) if len(ds.funds) else []
    by_type: dict[str, list[pd.Series]] = {}
    for r in fund_rows:
        by_type.setdefault(r["type"], []).append(c.clean(ds.navs[int(r["id"])]))
    cat = {k: t.category_index(v) for k, v in by_type.items()}
    out["funds.json"] = {
        "asof": max((r["nav_date"] for r in fund_rows), default=None), "rows": fund_rows,
        "details": {str(k): v for k, v in ds.fund_details.items()},
        "counts": {k: len(v) for k, v in by_type.items()}, "source": ds.sources.get("funds"),
    }
    out["series_funds.json"] = {str(r["id"]): _pack(_weekly(c.clean(ds.navs[int(r["id"])]))) for r in fund_rows}

    # Kênh đầu tư
    start_year = int(cfg["analysis"]["start_year"])
    series: dict[str, pd.Series] = {}
    meta = {k: dict(v) for k, v in CHANNEL_META.items()}
    if bench is not None:
        series["vnindex"] = bench
    if len(cat.get("STOCK", [])):
        series["fund_stock"] = cat["STOCK"]
    if len(cat.get("BOND", [])):
        series["fund_bond"] = cat["BOND"]
    if len(ds.gold_hist) > 250:
        series["gold"] = ds.gold_hist
        meta["gold"]["name"] = "Vàng miếng SJC" if ds.gold_kind == "sjc" else "Vàng (giá thế giới quy đổi)"
        meta["gold"]["note"] = ("Giá bán niêm yết vàng miếng SJC." if ds.gold_kind == "sjc" else
                                "Giá vàng thế giới đổi ra đồng/lượng theo tỷ giá; chưa gồm chênh lệch với giá SJC trong nước.")
    rates = {y: v / 100.0 for y, v in ds.deposit_rates.items()}
    if rates:
        rates.setdefault(today.year, rf)
        series["deposit"] = c.compound_index(rates, f"{max(start_year, min(rates))}-01-01", today)
    if len(ds.usd_hist) > 250:
        series["usd"] = ds.usd_hist
    if len(ds.btc_usd) > 250 and len(ds.usd_hist) > 250 and cfg["features"].get("btc"):
        both = pd.concat([c.clean(ds.btc_usd), c.clean(ds.usd_hist)], axis=1, sort=True).sort_index().ffill().dropna()
        series["btc"] = both.iloc[:, 0] * both.iloc[:, 1]
    pack = t.channel_pack(series, meta, ds.cpi, start_year)
    pack.update({"rf": rf, "rf_note": rf_note, "sources": {k: ds.sources.get(v) for k, v in
                 {"vnindex": "indices", "fund_stock": "funds", "fund_bond": "funds", "gold": "gold",
                  "deposit": "deposit", "usd": "usd", "btc": "btc"}.items() if k in series}})
    out["channels.json"] = pack

    # Tổng quan
    usd_spot = (ds.fx_spot or {}).get("USD")
    out["market.json"] = {
        "indices": sorted(idx_rows, key=lambda r: list(INDEX_NAMES).index(r["key"]) if r["key"] in INDEX_NAMES else 99),
        "breadth": t.breadth(stock_rows),
        "spot": t._round_tree({"gold": ds.gold_spot, "usd": usd_spot,
                               "deposit": cfg["reference"].get("deposit_now")}),
    }
    out["series_indices.json"] = idx_series
    out["reference.json"] = {k: cfg["reference"][k] for k in ("updated", "taxes", "calculator_defaults")
                             if k in cfg["reference"]}
    out["meta.json"] = {
        "mode": ds.mode, "asof": ds.asof,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "site": {**{k: cfg["site"][k] for k in ("name", "tagline", "url", "author", "channel_name", "channel_url", "repo", "contact")},
                 "owner": cfg["site"].get("owner"), "socials": cfg["site"].get("socials") or []},
        "features": cfg["features"], "rf": rf, "rf_note": rf_note,
        "counts": {"indices": len(idx_rows), "stocks": len(stock_rows), "funds": len(fund_rows),
                   "channels": len(pack["channels"])},
        "datasets": {
            "indices": {"asof": max((r["date"] for r in idx_rows), default=None), "source": ds.sources.get("indices")},
            "stocks": {"asof": out["stocks.json"]["asof"], "source": ds.sources.get("stocks")},
            "funds": {"asof": out["funds.json"]["asof"], "source": ds.sources.get("funds")},
            "channels": {"asof": max((ch["last"] for ch in pack["channels"]), default=None), "source": "Tổng hợp"},
        },
        "health": ds.health, "notes": ds.notes[:60],
    }
    if ds.climate:
        out["meta.json"]["climate"] = ds.climate
    return out


def gold_store_frame(ds: Dataset) -> pd.DataFrame | None:
    log = ds.gold_sjc_log
    if not len(log):
        return None
    return pd.DataFrame({"date": log.index.strftime("%Y-%m-%d"), "sell": np.round(log.to_numpy(), 0)})


def is_publishable(packs: dict[str, dict]) -> tuple[bool, str]:
    """Chỉ xuất bản khi có đủ dữ liệu cốt lõi; nếu không thì giữ nguyên bản đang chạy."""
    counts = packs["meta.json"]["counts"]
    if counts["indices"] == 0 and counts["funds"] == 0 and counts["stocks"] == 0:
        return False, "Không lấy được bộ dữ liệu cốt lõi nào (chỉ số, cổ phiếu, quỹ)."
    for name, obj in packs.items():
        bad = _find_nonfinite(obj)
        if bad:
            return False, f"{name}: có giá trị không hợp lệ tại {bad}"
    return True, "ok"


def _find_nonfinite(o, path: str = "") -> str | None:
    if isinstance(o, float) and not math.isfinite(o):
        return path or "/"
    if isinstance(o, dict):
        for k, v in o.items():
            hit = _find_nonfinite(v, f"{path}/{k}")
            if hit:
                return hit
    elif isinstance(o, list):
        for i, v in enumerate(o):
            hit = _find_nonfinite(v, f"{path}[{i}]")
            if hit:
                return hit
    return None
