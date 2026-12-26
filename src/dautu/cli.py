"""Dòng lệnh ``dautu``.

    dautu build --mode demo            dựng website bằng dữ liệu mẫu (không cần mạng)
    dautu build --mode real            lấy dữ liệu thật rồi dựng (chạy trong GitHub Actions)
    dautu check --dir build/site       soát lại bản đã dựng: tuân thủ nội dung, liên kết, JSON
    dautu build --mode demo --standalone --no-repo-link --snapshot --hide-demo --out build/artifact     bản một trang cho Artifact

Mã thoát: 0 = xong; 2 = dữ liệu không đủ để xuất bản (giữ nguyên bản đang chạy); 3 = vi phạm bộ lọc tuân thủ
hoặc bản dựng lỗi.
"""
from __future__ import annotations

import argparse
import json
import sys

import yaml
from pathlib import Path

from . import channels, compliance, crypto, demo, funds_live, pipeline, realty, review, sitegen, stocks_live, validate, snapshot, weekly
from .http import FetchError, Fetcher


def cmd_build(args) -> int:
    root = Path(args.root).resolve()
    out = Path(args.out).resolve()
    cfg = pipeline.load_config(root)
    if args.site_url:
        cfg["site"]["url"] = args.site_url
    if args.standalone:
        cfg["site"]["standalone"] = True
    if args.no_repo_link:
        cfg["site"]["repo"] = ""
    prev = Path(args.prev).resolve() / "data" / "store" if args.prev else None
    if args.mode == "demo":
        ds = demo.build(today=args.today)
    else:
        ds = pipeline.collect_real(cfg, Fetcher(offline=args.offline, budget_seconds=args.budget or None), prev)
    issues = validate.check_dataset(ds)
    dropped = validate.drop_errors(ds, issues)
    packs = pipeline.analyze(ds, cfg)
    if args.snapshot:
        snap = snapshot.load(root)
        bad = snapshot.check(snap) if snap else []
        if bad:
            print("[dautu] KHÔNG XUẤT BẢN: số liệu nhập tay lệch:", "; ".join(bad))
            return 2
        snapshot.apply(packs, snap)
    pack_issues = validate.check_packs(packs)
    packs["meta.json"]["quality"] = validate.summarize(issues + pack_issues)
    packs["meta.json"]["quality"]["dropped"] = dropped
    ok, why = pipeline.is_publishable(packs)
    print(f"[dautu] chế độ={ds.mode} ngày={ds.asof} số liệu={packs['meta.json']['counts']} "
          f"lỗi={packs['meta.json']['quality']['errors']} cảnh báo={packs['meta.json']['quality']['warnings']}")
    for note in ds.notes[:40]:
        print("  ghi chú:", note)
    if not ok or any(i.level == "error" for i in pack_issues):
        print("[dautu] KHÔNG XUẤT BẢN:", why if not ok else "; ".join(i.msg for i in pack_issues if i.level == "error"))
        return 2
    extra = {}
    store = pipeline.gold_store_frame(ds)
    if store is not None:
        extra["data/store/gold_sjc.csv"] = store.to_csv(index=False)
    if args.hide_demo:
        if ds.mode != "demo":
            print("[dautu] --hide-demo chỉ dùng với --mode demo")
            return 3
        snapshot.hide_demo(packs)
        extra = {}
        if args.stocks and Path(args.stocks).exists():
            pack = json.loads(Path(args.stocks).read_text(encoding="utf-8"))
            bad = stocks_live.check(pack, len(stocks_live.load_watchlist(root)["codes"]))
            if bad:
                print("[dautu] BỎ QUA danh mục cổ phiếu:", "; ".join(bad[:8]))
            else:
                extra = stocks_live.apply(packs, pack)
    reports, events, pages, hist = [], [], [], []
    if args.weekly and Path(args.weekly).exists():
        got = json.loads(Path(args.weekly).read_text(encoding="utf-8"))
        store, hist = got["reports"], review.merge(review.unpack_rows(got["history"])) if got.get("history") else []
        bad = weekly.check(store) + review.check(hist)
        if bad:
            print("[dautu] KHÔNG XUẤT BẢN: bài đánh giá lệch:", "; ".join(bad))
            return 2
        pk = json.loads(Path(args.stocks).read_text(encoding="utf-8")) if args.stocks and Path(args.stocks).exists() else None
        evs, notes = review.load_events(root), review.load_commentary(root)
        reports = weekly.items(store, {"history": hist, "events": evs, "notes": notes, "pack": pk})
        if hist:
            reports += review.items(hist, pk, evs, notes)
            events, pages = review.events_pack(evs, hist, pk), [review.events_page(evs, hist, pk)]
            extra[review.STORE] = json.dumps(review.pack_rows(hist), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        extra[weekly.STORE] = json.dumps({"reports": store}, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if args.funds and args.hide_demo and Path(args.funds).exists():
        fp = json.loads(Path(args.funds).read_text(encoding="utf-8"))
        bad = funds_live.check(fp)
        if bad:
            print("[dautu] BỎ QUA mục quỹ mở:", "; ".join(bad[:8]))
        else:
            funds_live.apply(packs, fp, hist)
    coins, ccfg = None, crypto.load(root)
    if ccfg and args.crypto and Path(args.crypto).exists():
        cp = json.loads(Path(args.crypto).read_text(encoding="utf-8"))
        bad = crypto.check(cp, ccfg)
        if bad:
            print("[dautu] BỎ QUA mục crypto:", "; ".join(bad[:8]))
        else:
            coins = crypto.item(ccfg, cp)
            extra[crypto.STORE] = coins["store"]
    stats = sitegen.build_site(packs, cfg, root, out, extra, reports, events, pages, realty.load(root), coins, channels.load(root), hist)
    hits = compliance.scan_dir(out)
    links = sitegen.check_links(out)
    for h in hits:
        print(f"[tuân thủ] {h.file}: “{h.phrase}” … {h.context}")
    for bad in links:
        print("[liên kết hỏng]", bad)
    print(f"[dautu] đã dựng {stats['files']} tệp, {stats['bytes'] / 1e6:.2f} MB, bản {stats['build_id']} → {out}")
    if not stats["has_vendor"] and not cfg["site"].get("standalone"):
        print("[dautu] CẢNH BÁO: chưa có thư viện biểu đồ và phông chữ tự host nên website chỉ hiện bảng số liệu. "
              "Chạy: npm ci --prefix tools/vendor_build && python tools/vendor.py rồi dựng lại.")
    return 3 if hits or links else 0


def cmd_check(args) -> int:
    out = Path(args.dir).resolve()
    problems = [f"tuân thủ: {h.file}: {h.phrase}" for h in compliance.scan_dir(out)]
    problems += [f"liên kết: {x}" for x in sitegen.check_links(out)]
    for p in sorted((out / "data").glob("*.json")):
        try:
            json.loads(p.read_text(encoding="utf-8"), parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
        except ValueError as exc:
            problems.append(f"json: {p.name}: {exc}")
    for p in problems:
        print("[lỗi]", p)
    print(f"[dautu] soát {out}: {len(problems)} vấn đề")
    return 3 if problems else 0


def _write_snapshot(root: Path, snap: dict, patch: dict, dry_run: bool, force: bool = False) -> int:
    """Gộp bản vá, đối chiếu, ghi ``config/snapshot.yaml``. Mã 0 = ổn (kể cả không có gì đổi), 2 = số liệu lệch."""
    try:
        new = snapshot.update(snap, patch)
    except (ValueError, KeyError) as e:
        print(f"[dautu] KHÔNG CẬP NHẬT: {e}", file=sys.stderr)
        return 2
    errs = snapshot.check(new) + snapshot.sanity(new)
    if errs:
        print("[dautu] KHÔNG CẬP NHẬT: số liệu lệch:\n  - " + "\n  - ".join(errs), file=sys.stderr)
        return 2
    text = snapshot.render(new)
    if yaml.safe_load(text) != yaml.safe_load(snapshot.render(yaml.safe_load(text))):
        print("[dautu] KHÔNG CẬP NHẬT: lỗi ghi tệp", file=sys.stderr)
        return 2
    b = snapshot.board(new)
    v = next(i for i in b["indices"] if i["key"] == "VNINDEX")
    print(f"[dautu] số liệu ngày {new['asof']}: VN-Index {v['last']:.2f} ({v['pts_1d']:+.2f}), {len(new['sessions'])} phiên lưu")
    strip = lambda s: {k: v for k, v in s.items() if k != "sources"}   # noqa: E731
    if not force and strip(yaml.safe_load(text)) == strip(snap):
        print("[dautu] không có số liệu mới, giữ nguyên tệp")
        return 0
    if dry_run:
        print(text)
        return 0
    (root / "config" / "snapshot.yaml").write_text(text, encoding="utf-8")
    print(f"[dautu] đã ghi {root / 'config' / 'snapshot.yaml'}")
    return 0


def cmd_snapshot_fetch(args) -> int:
    """Lấy số liệu cuối ngày thẳng từ API công khai (VNDirect, DNSE, GiaVang.net, BTMC, gold-api.com, Vietcombank)."""
    from datetime import date as _date
    from .sources import live
    root = Path(args.root)
    snap = snapshot.load(root)
    f = Fetcher(budget_seconds=args.budget or None)
    repo_snap = snap
    if args.base_url:
        snap = live.pick_base(snap, f, args.base_url)
    if not args.today:
        snap = live.drop_open_session(snap, live.today_vn(), live.session_closed())
    patch, issues = live.build_patch(snap, f, today=_date.fromisoformat(args.today) if args.today else None)
    for i in issues:
        print(f"[dautu] lưu ý: {i}")
    if not patch:
        print("[dautu] KHÔNG CÓ SỐ LIỆU: mọi nguồn đều lỗi hoặc trống", file=sys.stderr)
        if snap is not repo_snap:                       # vẫn giữ số của bản đang chạy, không lùi về số cũ hơn trong repo
            _write_snapshot(root, snap, {}, args.dry_run, force=True)
        return 3
    if args.save_patch:
        Path(args.save_patch).write_text(json.dumps(patch, ensure_ascii=False, indent=1), encoding="utf-8")
    return _write_snapshot(root, snap, patch, args.dry_run, force=snap is not repo_snap)


def cmd_stocks_fetch(args) -> int:
    """Lấy danh mục cổ phiếu theo dõi (config/watchlist.yaml) từ API công khai; không đạt thì dùng bản đang chạy."""
    root = Path(args.root)
    watch = stocks_live.load_watchlist(root)
    f = Fetcher(budget_seconds=args.budget or None)
    now = pipeline.load_config(root)["reference"].get("deposit_now") or {}
    data, issues = stocks_live.collect(watch, f)
    pack = stocks_live.build(watch, data, float(now.get("rate_12m") or 5.0) / 100.0)
    errs = stocks_live.check(pack, len(watch["codes"]))
    for i in issues:
        print(f"[dautu] lưu ý: {i}")
    code = 0
    if errs:
        print("[dautu] danh mục mới KHÔNG ĐẠT: " + "; ".join(errs[:8]), file=sys.stderr)
        pack = stocks_live.previous(Fetcher(budget_seconds=60, min_interval=0.05), args.base_url) if args.base_url else None
        if not pack or stocks_live.check(pack, len(watch["codes"])):
            return 3
        print("[dautu] dùng lại danh mục của bản đang chạy")
        code = 4
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pack, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"[dautu] danh mục cổ phiếu: {len(pack['stocks']['rows'])}/{len(watch['codes'])} mã, giá ngày {pack['stocks']['asof']} → {out}")
    return code


def cmd_funds_fetch(args) -> int:
    """NAV các quỹ mở từ Fmarket; không đạt thì dùng gói đang chạy trên website."""
    now = pipeline.load_config(Path(args.root))["reference"].get("deposit_now") or {}
    data, issues = funds_live.collect(Fetcher(budget_seconds=args.budget or None, min_interval=0.5))
    for i in issues[:20]:
        print(f"[dautu] lưu ý: {i}")
    pack, code = funds_live.build(data, float(now.get("rate_12m") or 5.0) / 100.0), 0
    errs = funds_live.check(pack)
    if errs:
        print("[dautu] quỹ mở KHÔNG ĐẠT: " + "; ".join(errs[:8]), file=sys.stderr)
        pack = funds_live.previous(Fetcher(budget_seconds=60), args.base_url) if args.base_url else None
        if not pack or funds_live.check(pack):
            return 3
        print(f"[dautu] dùng lại quỹ mở của bản đang chạy, NAV ngày {pack['funds']['asof']}")
        code = 4
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pack, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    fu = pack["funds"]
    print(f"[dautu] quỹ mở: {len(fu['rows'])}/{fu['listed']} quỹ, NAV ngày {fu['asof']}, bỏ {fu['dropped']} điểm lỗi, "
          f"để trống {', '.join(r['code'] for r in fu['rows'] if r['off']) or 'không quỹ nào'} → {out}")
    return code


def cmd_crypto_fetch(args) -> int:
    """Giá đóng cửa ngày của các đồng trong config/crypto.yaml; không đạt thì dùng gói đang chạy trên website."""
    cfg = crypto.load(Path(args.root))
    pack, issues = crypto.collect(cfg, Fetcher(budget_seconds=args.budget or None, min_interval=0.25))
    for i in issues:
        print(f"[dautu] lưu ý: {i}")
    errs, code = crypto.check(pack, cfg), 0
    old = crypto.previous(Fetcher(budget_seconds=60), args.base_url) if args.base_url and (errs or not pack["caps"] or not pack["global"]) else None
    if errs:
        print("[dautu] giá crypto mới KHÔNG ĐẠT: " + "; ".join(errs[:8]), file=sys.stderr)
        if not old or crypto.check(old, cfg):
            return 3
        print(f"[dautu] dùng lại giá crypto của bản đang chạy, ngày {old['asof']}")
        pack, code = old, 4
    elif old and not crypto.check(old, cfg) and (date.fromisoformat(pack["asof"]) - date.fromisoformat(old["asof"])).days <= 3:
        pack["caps"], pack["global"] = pack["caps"] or old.get("caps") or {}, pack["global"] or old.get("global")      # vốn hóa cũ tối đa 3 ngày
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(pack, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"[dautu] crypto: {len(pack['series'])}/{len(cfg['coins'])} đồng, giá ngày {pack['asof']}, nguồn {pack['source']} → {out}")
    return code


def cmd_weekly(args) -> int:
    """Bản ghi các tuần đã khép và lịch sử phiên, nối với phần đã đăng trên website; bài tháng, quý, năm dựng từ lịch sử này."""
    from datetime import date as _date
    from .sources import live
    root = Path(args.root)
    try:
        store = weekly.previous(Fetcher(budget_seconds=60), args.base_url) if args.base_url else []
        hist = review.previous(Fetcher(budget_seconds=60), args.base_url) if args.base_url else []
    except FetchError as e:
        print(f"[dautu] KHÔNG ĐỌC ĐƯỢC các bài và lịch sử phiên đã đăng ({e}); dừng để không làm mất bài cũ", file=sys.stderr)
        return 5
    pack = json.loads(Path(args.stocks).read_text(encoding="utf-8")) if args.stocks and Path(args.stocks).exists() else None
    snap = snapshot.load(root)
    hist = review.merge(review.load_seed(root), hist, snapshot.sessions(snap))
    new = weekly.update(store, snap, pack, _date.fromisoformat(args.today) if args.today else live.today_vn())
    errs = weekly.check(new)
    if errs:
        print("[dautu] bài tuần mới KHÔNG ĐẠT, giữ các tuần cũ: " + "; ".join(errs), file=sys.stderr)
        new = store
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"reports": new, "history": review.pack_rows(hist)}, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(f"[dautu] đánh giá tuần: {len(new)} bài, {len(hist)} phiên lịch sử" + (f", mới nhất: {weekly.title(new[0])}" if new else "") + f" → {out}")
    return 0


def cmd_snapshot_update(args) -> int:
    """Nạp bản vá JSON vào config/snapshot.yaml; chỉ ghi khi qua mọi bước đối chiếu."""
    root = Path(args.root)
    patch = json.loads(Path(args.patch).read_text(encoding="utf-8"))
    return _write_snapshot(root, snapshot.load(root), patch, args.dry_run)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dautu", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="thu thập (hoặc sinh mẫu), phân tích và dựng website")
    b.add_argument("--mode", choices=["demo", "real"], default="demo")
    b.add_argument("--out", default="build/site")
    b.add_argument("--root", default=str(pipeline.ROOT))
    b.add_argument("--prev", help="thư mục bản đã xuất bản lần trước (để cộng dồn chuỗi lưu trữ)")
    b.add_argument("--today", help="ngày giả định cho dữ liệu mẫu (YYYY-MM-DD)")
    b.add_argument("--site-url", help="ghi đè URL gốc của website")
    b.add_argument("--offline", action="store_true", help="không gọi mạng (kiểm thử)")
    b.add_argument("--snapshot", action="store_true",
                   help="thay dải giá trên cùng bằng số liệu thật nhập tay trong config/snapshot.yaml")
    b.add_argument("--hide-demo", action="store_true",
                   help="bỏ toàn bộ dữ liệu mẫu, ẩn mục Kênh đầu tư, Quỹ mở, Cổ phiếu (dùng kèm --snapshot cho bản xem trước)")
    b.add_argument("--stocks", help="tệp JSON do stocks-fetch tạo: đưa danh mục cổ phiếu thật vào bản dựng (dùng kèm --hide-demo)")
    b.add_argument("--weekly", help="tệp JSON do lệnh weekly tạo: đưa các bài tổng kết tuần vào bản dựng")
    b.add_argument("--crypto", help="tệp JSON do crypto-fetch tạo: đưa mục Crypto vào bản dựng")
    b.add_argument("--funds", help="tệp JSON do funds-fetch tạo: mở mục Quỹ mở bằng số liệu thật (dùng kèm --hide-demo)")
    b.add_argument("--standalone", action="store_true",
                   help="chỉ dựng ứng dụng một trang (index.html + assets + data), dùng khi xuất bản làm Artifact")
    b.add_argument("--no-repo-link", action="store_true", help="bỏ liên kết “Mã nguồn” ở chân trang")
    b.add_argument("--budget", type=float, default=1500, help="số giây tối đa cho việc thu thập dữ liệu thật (0 = không giới hạn)")
    b.set_defaults(fn=cmd_build)
    k = sub.add_parser("check", help="soát bản đã dựng")
    k.add_argument("--dir", default="build/site")
    k.set_defaults(fn=cmd_check)
    s = sub.add_parser("snapshot-update", help="nạp số liệu mới (JSON) vào config/snapshot.yaml sau khi đối chiếu")
    s.add_argument("--patch", required=True, help="tệp JSON: sessions, gold, gold_world, usd, deposit, sources, climate, pts")
    s.add_argument("--root", default=str(pipeline.ROOT))
    s.add_argument("--dry-run", action="store_true", help="chỉ kiểm tra và in kết quả, không ghi tệp")
    s.set_defaults(fn=cmd_snapshot_update)
    sf = sub.add_parser("snapshot-fetch", help="lấy số liệu cuối ngày thẳng từ API công khai và ghi config/snapshot.yaml")
    sf.add_argument("--root", default=str(pipeline.ROOT))
    sf.add_argument("--today", help="ngày coi là hôm nay (YYYY-MM-DD), mặc định theo giờ Việt Nam")
    sf.add_argument("--budget", type=float, default=120, help="số giây tối đa cho việc gọi mạng")
    sf.add_argument("--base-url", help="URL snapshot.json của bản đang chạy; mới hơn repo thì lấy làm gốc (giữ mốc so sánh giữa các lần dựng)")
    sf.add_argument("--save-patch", help="ghi bản vá lấy được ra tệp JSON (để kiểm tra)")
    sf.add_argument("--dry-run", action="store_true", help="chỉ kiểm tra và in kết quả, không ghi tệp")
    sf.set_defaults(fn=cmd_snapshot_fetch)
    st = sub.add_parser("stocks-fetch", help="lấy danh mục cổ phiếu theo dõi từ API công khai, ghi ra tệp JSON cho bước build --stocks")
    st.add_argument("--root", default=str(pipeline.ROOT))
    st.add_argument("--out", default="build/stocks_pack.json")
    st.add_argument("--budget", type=float, default=300, help="số giây tối đa cho việc gọi mạng")
    st.add_argument("--base-url", help="URL website đang chạy: lấy lại danh mục cũ khi lượt mới không đạt")
    st.set_defaults(fn=cmd_stocks_fetch)
    fn = sub.add_parser("funds-fetch", help="lấy NAV các quỹ mở từ Fmarket, ghi ra tệp JSON cho bước build --funds")
    fn.add_argument("--root", default=str(pipeline.ROOT))
    fn.add_argument("--out", default="build/funds_pack.json")
    fn.add_argument("--budget", type=float, default=240, help="số giây tối đa cho việc gọi mạng")
    fn.add_argument("--base-url", help="URL website đang chạy: lấy lại gói cũ khi lượt mới không đạt")
    fn.set_defaults(fn=cmd_funds_fetch)
    cr = sub.add_parser("crypto-fetch", help="lấy giá đóng cửa ngày của các đồng trong config/crypto.yaml, ghi ra tệp JSON cho bước build --crypto")
    cr.add_argument("--root", default=str(pipeline.ROOT))
    cr.add_argument("--out", default="build/crypto_pack.json")
    cr.add_argument("--budget", type=float, default=90, help="số giây tối đa cho việc gọi mạng")
    cr.add_argument("--base-url", help="URL website đang chạy: lấy lại gói cũ khi lượt mới không đạt")
    cr.set_defaults(fn=cmd_crypto_fetch)
    w = sub.add_parser("weekly", help="tạo bài tổng kết tuần từ config/snapshot.yaml và gói cổ phiếu, ghi ra tệp JSON cho bước build --weekly")
    w.add_argument("--root", default=str(pipeline.ROOT))
    w.add_argument("--stocks", default="build/stocks_pack.json")
    w.add_argument("--base-url", help="URL website đang chạy: đọc lại các tuần đã đăng")
    w.add_argument("--today", help="ngày coi là hôm nay (YYYY-MM-DD)")
    w.add_argument("--out", default="build/weekly.json")
    w.set_defaults(fn=cmd_weekly)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
