// worker/crypto.js (không gọi mạng), phần phủ giá đang chạy và các phép tính của công cụ ở trang nhóm kênh.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath, pathToFileURL } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "crypto-")), "crypto.mjs");
fs.copyFileSync(path.join(root, "worker/crypto.js"), tmp);
const W = await import(pathToFileURL(tmp));
const close = { BTC: 50000, ETH: 1600, TON: 1.6 };
const bin = [{ symbol: "BTCUSDT", lastPrice: "49000.5", openPrice: "50000" }, { symbol: "ETHUSDT", lastPrice: "1616", openPrice: "1600" }, { symbol: "LAUSDT", lastPrice: "0", openPrice: "1" }];
const cb = { "BTC-USD": { stats_24hour: { last: "49100", open: "50000" } }, "TON-USD": { stats_24hour: { last: "0.5", open: "0.5" } } };

test("Binance trước, chỉ giữ giá hợp lệ", async () => {
  const urls = [], { out, errors } = await W.build(0, close, async (u) => { urls.push(u); return bin; });
  assert.deepEqual(out.px, { BTC: [49000.5, -0.01999], ETH: [1616, 0.01] });
  assert.equal(out.source, "Binance"); assert.equal(errors.length, 0); assert.equal(urls.length, 1);
  assert.ok(decodeURIComponent(urls[0]).endsWith('symbols=["BTCUSDT","ETHUSDT","TONUSDT"]'));
});
test("Binance từ chối thì dùng Coinbase, bỏ đồng trùng mã lệch giá", async () => {
  const { out, errors } = await W.build(0, close, async (u) => { if (u.includes("binance")) throw new Error("HTTP 451"); return cb; });
  assert.equal(out.source, "Coinbase"); assert.deepEqual(Object.keys(out.px), ["BTC"]); assert.equal(errors.length, 1);
  assert.equal((await W.build(0, close, async () => { throw new Error("x"); })).out, null);
});
function load(...names) {
  const DT = { views: {}, fmt: {}, el: () => ({}), F: {}, meta: null, store: { get: () => null, set: () => true } };
  const ctx = vm.createContext({ window: { DT }, document: {}, Intl, Math, Object, Array });
  for (const n of names) vm.runInContext(fs.readFileSync(path.join(root, "site/assets/js", n), "utf8"), ctx);
  return DT;
}
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ≠ ${b}`);
test("phủ giá đang chạy: từ đầu năm và khoảng cách đỉnh tính lại, cột 30 ngày giữ nguyên", () => {
  const DT = load("view-crypto.js"), r = { symbol: "BTC", price: 100, high: 200, cap: 10, off_high: -0.5, ret: { "1D": 0.01, "30D": -0.2, YTD: -0.5 } };
  const x = DT.cryptoRow(r, { px: { BTC: [110, 0.03] } });
  near(x.ret.YTD, -0.45); near(x.off_high, -0.45); near(x.cap, 11); assert.equal(x.ret["1D"], 0.03); assert.equal(x.ret["30D"], -0.2); assert.equal(DT.cryptoRow(r, null), r);
  const s = DT.cryptoStress({ total: 500, share: 0.1, drop: 0.6 });
  near(s.lost, 30); near(s.ofTotal, 0.06); near(s.recover, 1.5); assert.equal(DT.cryptoStress({ total: 0, share: 0.1, drop: 0.6 }), null);
});
test("công cụ ở trang nhóm: phí bảo hiểm, hòa vốn, đòn bẩy", () => {
  const DT = load("view-groups.js"), p = DT.ilpPlan({ premium: 10, years: 3, fee1: 0.5, fee2: 0.2, fee3: 0, charge: 1, rate: 0.1 });
  const y1 = (10 * 0.5 - 1) * 1.1, y2 = (y1 + 8 - 1) * 1.1, y3 = (y2 + 10 - 1) * 1.1;
  near(p.last.value, y3); assert.equal(p.last.paid, 30); assert.equal(p.even, null);
  assert.equal(DT.ilpPlan({ premium: 10, years: 5, fee1: 0, fee2: 0, fee3: 0, charge: 0, rate: 0.01 }).even, 1);
  const b = DT.breakEven({ sales: 150, margin: 0.4, fixed: 45, capital: 300, cash: 150 });
  near(b.need, 112.5); near(b.profit, 15); near(b.payback, 20); near(b.runway, 10);
  assert.equal(DT.breakEven({ sales: 50, margin: 0.4, fixed: 45, capital: 300, cash: 150 }).payback, null);
  const l = DT.leverageLoss({ capital: 50, lev: 100, move: 0.005 });
  near(l.loss, 25); near(l.wipe, 0.01); near(DT.leverageLoss({ capital: 50, lev: 100, move: 0.05 }).loss, 50);
});
test("so sánh nhiều kênh: mức khớp, mức tăng cần có, sức chịu của danh mục", () => {
  const DT = load("view-groups.js", "view-portfolio.js"), it = [{ key: "a", scores: [5, 1], years: 0, min: 1, cls: "A", drop: 0 }, { key: "b", scores: [1, 5], years: 5, min: 1, cls: "B", drop: 50 }];
  DT.fmt.num = String; DT.fmt.money = String;
  assert.deepEqual([...DT.fitChannels(it, [0, 1], { years: 10, money: 100 })].map((x) => x.c.key), ["b", "a"]);
  assert.deepEqual([...DT.fitChannels(it, [0, 1], { years: 1, money: 100 })].map((x) => x.c.key), ["a", "b"]);          // không đủ thời gian: xếp cuối dù khớp hơn
  assert.equal(DT.fitChannels(it, [0, 0], { years: 1, money: 1 }), null);
  const m = { gain: 0.05, yield: 0.02, hold: 0.01, in: 0.01, out: 0.03 }, p = DT.channelPath(m, 3, 0.06);
  near(p.end, 0.99 * 1.06 ** 3 * 0.97); near(DT.channelPath({ ...m, gain: p.need }, 3, 0.06).end, 1.06 ** 3); near(p.cagr, p.end ** (1 / 3) - 1);
  const h = DT.portfolioHealth({ A: { value: 60, weight: 0.6 }, B: { value: 30, weight: 0.3 }, "Khác": { value: 10, weight: 0.1 } }, 100, it);
  near(h.loss, 15); near(h.quick, 0.3); assert.equal(h.top.cls, "A"); assert.deepEqual([...h.unknown], ["Khác"]);
});
