// Kiểm thử worker/live.js (hàm thuần, không gọi mạng) và phần phủ số trong phiên của site/assets/js/live.js.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath, pathToFileURL } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "live-")), "live.mjs");
fs.copyFileSync(path.join(root, "worker/live.js"), tmp);
const W = await import(pathToFileURL(tmp));
const MON = Date.parse("2026-12-28T03:32:00Z"), D = "2026-12-28";                       // thứ Hai 10:32 giờ VN
const ix = (code, close, change, vol = 1e8, date = D) => ({ code, date, close, change, accumulatedVol: vol, nmValue: 5.5e12, advances: 100, declines: 200, noChange: 50 });
const st = (code, close, ref, date = D) => ({ code, date, close, basicPrice: ref, ceilingPrice: ref * 1.07, floorPrice: ref * 0.93, nmVolume: 1e6, nmValue: 4e10 });

test("giờ Việt Nam và trạng thái phiên", () => {
  assert.deepEqual([W.vnClock(MON).date, W.vnClock(MON).time, W.vnClock(MON).open], [D, "10:32", true]);
  assert.equal(W.vnClock(Date.parse("2026-12-26T03:32:00Z")).started, false);           // thứ Bảy
  assert.equal(W.vnClock(Date.parse("2026-12-28T01:59:00Z")).started, false);           // 08:59
  const late = W.vnClock(Date.parse("2026-12-28T09:00:00Z")); assert.ok(late.started && !late.open);
});
test("chỉ nhận số của đúng hôm nay, bỏ dòng giữ chỗ và số vô lý", () => {
  const got = W.parseIndices({ data: [ix("VNINDEX", 1580, 6.86), ix("HNX", 245.72, 0, 0), ix("VN30", 1660, 5, 1e7, "2026-12-25"), ix("UPCOM", 50, -70)] }, D);
  assert.deepEqual(Object.keys(got), ["VNINDEX"]);
  assert.ok(Math.abs(got.VNINDEX.chg - 6.86 / 1573.14) < 1e-9 && got.VNINDEX.value === 5500);
  const s = W.parseStocks({ data: [st("FPT", 48, 47.1), st("AAA", 10.7, 10), st("BBB", 9, 10, "2026-12-25"), st("CCC", 20, 10)] }, D);
  assert.deepEqual([Object.keys(s), s.FPT[0], s.FPT[3], s.AAA[3]], [["FPT", "AAA"], 48000, 0, 1]);
});
test("gộp nguồn: một nguồn lỗi không làm hỏng phần còn lại; trong phiên thiếu chỉ số do lỗi thì không đạt", async () => {
  const get = (fail) => async (u) => { if (fail && u.includes(fail)) throw new Error("x"); if (u.includes("vnmarket")) return { data: [ix("VNINDEX", 1580, 6.86)] }; if (u.includes("stock_prices")) return { data: [st("FPT", 48, 47.1)] }; if (u.includes("giavang")) return { data: [{ type_code: "SJL1L10", buy: 13150000, sell: 13550000 }] }; return { price: 3650.5 }; };
  let r = await W.build(MON, ["FPT"], get("gold-api"));
  assert.ok(r.ok && !r.out.xau && r.out.sjc.sell === 135500000 && r.out.stocks.FPT && r.out.next === 60);
  assert.equal((await W.build(MON, ["FPT"], get("vnmarket"))).ok, false);
  r = await W.build(Date.parse("2026-12-27T03:00:00Z"), ["FPT"], get("vnmarket"));
  assert.ok(r.ok && !Object.keys(r.out.indices).length && !Object.keys(r.out.stocks).length);            // Chủ nhật: không hỏi giá cổ phiếu
});
test("phủ số trong phiên lên trang", () => {
  const ctx = { window: { DT: { fmt: { date: (s) => s.split("-").reverse().join("/") } } }, document: {} };
  vm.runInNewContext(fs.readFileSync(path.join(root, "site/assets/js/live.js"), "utf8"), ctx);
  const DT = ctx.window.DT, L = { date: D, time: "10:32", open: true, xau: 3650, sjc: { buy: 132e6, sell: 136e6 }, indices: { VNINDEX: { last: 1580, pts: 6.86, chg: 6.86 / 1573.14, adv: 1, dec: 2, unch: 3 } }, stocks: { FPT: [48000, 0.0191, 40, 0] } };
  const m = { board: { asof: "2026-12-25", indices: [{ key: "VNINDEX", last: 1573.14, pts_1d: 2, chg_1d: 0.001, ytd: 1573.14 / 1784.49 - 1 }, { key: "VN30", last: 1667, pts_1d: 6 }], spot: { gold: { sell: 135.5e6, buy: 131e6, chg_1d: 0, date: "2026-12-26" }, gold_world: { usd_oz: 3637, chg_1d: 2, date: "2026-12-28" }, usd: { sell: 26100 } } } };
  const o = DT.overlay(m, L).board;
  assert.ok(o.indices[0].last === 1580 && Math.abs(o.indices[0].ytd - (1580 / 1784.49 - 1)) < 1e-12 && o.indices[1].last === 1667 && o.live.open);
  assert.ok(o.spot.gold.chg_1d === 5e5 && o.spot.gold_world.chg_1d === 15 && m.board.spot.gold.sell === 135.5e6);
  assert.equal(DT.overlay(m, Object.assign({}, L, { date: "2026-12-25" })).board.live, undefined);       // bản dựng đã có số chốt của ngày đó
  const data = { asof: "2026-12-25", rows: [{ symbol: "FPT", price: 47100 }, { symbol: "MBS", price: 14100, stale: true }] };
  assert.equal(DT.overlayRows(data, L), 1); assert.ok(data.rows[0].price === 48000 && data.rows[1].stale);
});
