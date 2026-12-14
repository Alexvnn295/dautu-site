#!/usr/bin/env python3
"""Thăm dò các nguồn dữ liệu thật: gọi mỗi điểm cuối một lần, ghi lại trạng thái, độ trễ, cấu trúc phản hồi
và kết quả của bộ đọc tương ứng. Dùng để biết nguồn nào chạy được từ máy đang đứng (ví dụ máy GitHub Actions)
trước khi tin vào lượt cập nhật hằng ngày.

    python tools/probe.py --out probe            # ghi probe/report.json, probe/report.md và mẫu phản hồi thô

Mã thoát luôn là 0: đây là công cụ chẩn đoán, không phải cổng chặn. Chỉ chạy ở nơi được phép gọi các nguồn này.
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dautu.http import FetchError, Fetcher  # noqa: E402
from dautu.sources import funds as F  # noqa: E402
from dautu.sources import macro as M  # noqa: E402
from dautu.sources import market as K  # noqa: E402
from dautu.sources import weather as W  # noqa: E402


def shape(obj, depth: int = 0):
    """Tóm tắt cấu trúc JSON (khoá, kiểu, độ dài) mà không chép toàn bộ dữ liệu."""
    if isinstance(obj, dict):
        if depth >= 3:
            return f"dict({len(obj)})"
        return {str(k)[:40]: shape(v, depth + 1) for k, v in list(obj.items())[:25]}
    if isinstance(obj, list):
        return {"list": len(obj), "item": shape(obj[0], depth + 1) if obj else None}
    return type(obj).__name__


def describe(result) -> dict:
    """Bộ đọc trả ra gì: số dòng, ngày đầu/cuối, vài giá trị cuối."""
    import pandas as pd
    if isinstance(result, pd.DataFrame):
        out = {"type": "DataFrame", "rows": len(result), "columns": list(result.columns)}
        if len(result) and "date" in result.columns:
            out.update(first=str(result["date"].iloc[0].date()), last=str(result["date"].iloc[-1].date()),
                       last_close=float(result["close"].iloc[-1]))
        elif len(result):
            out["head"] = json.loads(result.head(3).to_json(orient="records", force_ascii=False))
        return out
    if isinstance(result, pd.Series):
        out = {"type": "Series", "rows": len(result)}
        if len(result):
            out.update(first=str(result.index[0])[:10], last=str(result.index[-1])[:10], last_value=float(result.iloc[-1]))
        return out
    if isinstance(result, dict):
        if result and all(isinstance(v, pd.DataFrame) for v in result.values()):
            return {"type": "dict[DataFrame]", "keys": list(result)[:12],
                    "each": {k: describe(v) for k, v in list(result.items())[:4]}}
        return {"type": "dict", "size": len(result),
                "sample": json.loads(json.dumps(dict(list(result.items())[:4]), default=str, ensure_ascii=False))}
    if isinstance(result, (list, tuple)):
        return {"type": type(result).__name__, "size": len(result),
                "sample": json.loads(json.dumps(list(result)[:4], default=str, ensure_ascii=False))}
    return {"type": type(result).__name__, "value": str(result)[:200]}


def useful(result) -> bool:
    try:
        return len(result) > 0
    except TypeError:
        return result is not None


def build_checks(f: Fetcher, symbol: str, fund_id_arg: int, today: str):
    """Danh sách (nhãn, bộ dữ liệu, hàm gọi). Mỗi hàm dùng đúng adapter mà pipeline dùng."""
    state: dict = {}

    def fund_id() -> int:
        if fund_id_arg:
            return fund_id_arg
        df = state.get("funds")
        if df is None or not len(df):
            raise FetchError("chưa có danh sách quỹ để chọn mã thử")
        return int(df["id"].iloc[0])

    def funds_list():
        state["funds"] = F.fetch_funds(f)
        return state["funds"]

    return [
        ("Chỉ số (Vietcap)", "indices", lambda: K.fetch_vci_ohlc(f, ["VNINDEX", "VN30", "HNX", "UPCOM"], 30)),
        ("Giá cổ phiếu (Vietcap)", "stocks", lambda: K.fetch_vci_ohlc(f, [symbol, "VCB"], 30)),
        ("Lịch sử dài chỉ số (Vietcap, 6600 phiên)", "indices", lambda: K.fetch_vci_ohlc(f, ["VNINDEX"], 6600)),
        ("Danh mục mã (Vietcap)", "listing", lambda: K.fetch_vci_listing(f)),
        ("Rổ VN100 (Vietcap)", "universe", lambda: K.fetch_vci_group(f, "VN100")),
        ("Chỉ số cơ bản (Vietcap IQ)", "ratios", lambda: K.fetch_vci_ratios(f, symbol)),
        ("Chỉ số (DNSE Entrade)", "indices", lambda: K.fetch_entrade_ohlc(f, "VNINDEX", 60, True)),
        ("Giá cổ phiếu (DNSE Entrade)", "stocks", lambda: K.fetch_entrade_ohlc(f, symbol, 60, False)),
        ("Chỉ số (VNDirect dchart)", "indices", lambda: K.fetch_vnd_ohlc(f, "VNINDEX", 60, True)),
        ("Chỉ số (VNDirect FInfo)", "indices", lambda: K.fetch_vnd_finfo_ohlc(f, "VNINDEX", 60, True)),
        ("Giá cổ phiếu (VNDirect FInfo)", "stocks", lambda: K.fetch_vnd_finfo_ohlc(f, symbol, 60, False)),
        ("Danh mục mã (GitHub vnstock-js)", "listing", lambda: K.fetch_symbols_json(f)),
        ("Chỉ số cơ bản (GitHub vnstock-js)", "ratios", lambda: K.fetch_ratios_json(f)[1]),
        ("Danh sách quỹ (Fmarket)", "funds", funds_list),
        ("NAV quỹ (Fmarket)", "funds", lambda: F.fetch_nav(f, fund_id())),
        ("Danh mục quỹ (Fmarket)", "funds", lambda: F.fetch_detail(f, fund_id())["top"]),
        ("Tỷ giá (Vietcombank)", "fx", lambda: M.fetch_fx_vcb(f, today)),
        ("USD/VND lịch sử (Yahoo)", "usd", lambda: M.fetch_yahoo(f, "VND=X")),
        ("Vàng thế giới (Yahoo)", "gold", lambda: M.fetch_yahoo(f, "GC=F")),
        ("Giá vàng (BTMC)", "gold", lambda: M.fetch_gold_btmc(f)),
        ("Giá vàng (GiaVang.net)", "gold", lambda: M.fetch_gold_giavang(f)),
        ("Lãi suất tiền gửi (World Bank)", "deposit", lambda: M.fetch_worldbank(f, M.WB_DEPOSIT_RATE)),
        ("Lạm phát (World Bank)", "cpi", lambda: M.fetch_worldbank(f, M.WB_CPI)),
        ("Bitcoin (Binance)", "btc", lambda: M.fetch_btc(f, max_calls=1)),
        ("Thời tiết (MET Norway)", "weather", lambda: W.fetch(f).get("cities", {})),
    ]


def run(f: Fetcher, out: Path, symbol: str = "FPT", fund_id: int = 0, today: str | None = None) -> dict:
    (out / "raw").mkdir(parents=True, exist_ok=True)
    raw_log: list[tuple[str, object]] = []
    original = f.request

    def tap(source, url, **kw):                 # ghi lại phản hồi thô của mọi lần gọi để soát cấu trúc
        payload = original(source, url, **kw)
        raw_log.append((source, payload))
        return payload

    f.request = tap  # type: ignore[method-assign]
    today = today or M.now_vn_date()
    rows = []
    for label, dataset, call in build_checks(f, symbol, fund_id, today):
        n_before, t0 = len(f.log), time.monotonic()
        rec = {"check": label, "dataset": dataset, "ok": False}
        try:
            result = call()
            rec.update(ok=useful(result), parsed=describe(result))
            if not rec["ok"]:
                rec["error"] = "gọi được nhưng bộ đọc không ra dữ liệu (cấu trúc phản hồi có thể đã đổi)"
        except Exception as exc:  # noqa: BLE001
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        rec["seconds"] = round(time.monotonic() - t0, 2)
        rec["http"] = [{k: c.get(k) for k in ("host", "path", "status", "ms", "bytes", "attempts", "error")}
                       for c in f.log[n_before:]]
        rows.append(rec)
        print(("OK   " if rec["ok"] else "LỖI  ") + f"{label:45s} {rec['seconds']:6.2f}s  " + (rec.get("error") or ""))

    for i, (source, payload) in enumerate(raw_log):
        text = json.dumps(payload, ensure_ascii=False, default=str)
        (out / "raw" / f"{i:02d}_{source}.json").write_text(
            json.dumps({"shape": shape(payload), "head": text[:3000], "bytes": len(text)}, ensure_ascii=False, indent=1),
            encoding="utf-8")

    by_set: dict[str, list[bool]] = {}
    for r in rows:
        by_set.setdefault(r["dataset"], []).append(r["ok"])
    core = {k: any(by_set.get(k, [])) for k in ("indices", "stocks", "funds")}
    report = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "today_vn": today,
              "runner": {"python": platform.python_version(), "platform": platform.platform()},
              "summary": {"ok": sum(r["ok"] for r in rows), "total": len(rows), "core": core,
                          "publishable": any(core.values())},
              "checks": rows}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# Thăm dò nguồn dữ liệu — {report['at']}", "",
          f"Đạt {report['summary']['ok']}/{report['summary']['total']} phép thử. Dữ liệu cốt lõi: " +
          ", ".join(f"{k} {'có' if v else 'KHÔNG'}" for k, v in core.items()) + ".", "",
          "| Phép thử | Kết quả | Giây | HTTP | Ghi chú |", "|---|---|---:|---|---|"]
    for r in rows:
        status = ", ".join(str(h.get("status") or h.get("error") or "?") for h in r["http"]) or "—"
        note = r.get("error") or json.dumps({k: v for k, v in r.get("parsed", {}).items()
                                             if k in ("rows", "size", "first", "last", "keys")}, ensure_ascii=False)
        md.append(f"| {r['check']} | {'đạt' if r['ok'] else 'LỖI'} | {r['seconds']} | {status} | "
                  f"{note.replace('|', '/')[:160]} |")
    (out / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n{report['summary']['ok']}/{report['summary']['total']} phép thử đạt → {out}/report.md")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="probe")
    ap.add_argument("--symbol", default="FPT")
    ap.add_argument("--fund-id", type=int, default=0, help="mã quỹ Fmarket để thử NAV (0 = lấy quỹ đầu danh sách)")
    args = ap.parse_args(argv)
    # Mỗi nguồn chỉ gọi vài lần, không ngắt mạch (cần thấy lỗi của từng điểm cuối), tổng thời gian tối đa 10 phút.
    run(Fetcher(min_interval=0.5, retries=1, breaker_after=99, budget_seconds=600), Path(args.out), args.symbol, args.fund_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
