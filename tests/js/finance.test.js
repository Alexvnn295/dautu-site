// Kiểm thử thư viện tính toán phía trình duyệt bằng ví dụ tính tay. Chạy: node --test tests/js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const F = require("../../site/assets/js/finance.js");

const near = (a, b, tol = 1e-9) => assert.ok(Math.abs(a - b) <= tol, `${a} ≠ ${b} (±${tol})`);
const day = (iso) => Date.parse(iso + "T00:00:00Z") / 86400000;

test("monthlyRate ghép 12 tháng ra đúng lãi suất năm", () => {
  near(Math.pow(1 + F.monthlyRate(0.08), 12), 1.08);
  assert.equal(F.monthlyRate(0), 0);
});

test("futureValue: chỉ có vốn ban đầu", () => {
  const r = F.futureValue({ principal: 100e6, monthly: 0, annualRate: 0.08, years: 20 });
  near(r.value, 100e6 * Math.pow(1.08, 20), 1e-3);          // ≈ 466,1 triệu, khớp bài "Lãi kép"
  near(r.invested, 100e6);
  assert.equal(r.byYear.length, 20);
  near(r.byYear[0].value, 108e6, 1e-3);
});

test("futureValue: góp đều cuối mỗi tháng khớp công thức niên kim", () => {
  const rm = Math.pow(1.08, 1 / 12) - 1, n = 180;
  const expected = 100e6 * Math.pow(1 + rm, n) + 5e6 * (Math.pow(1 + rm, n) - 1) / rm;
  const r = F.futureValue({ principal: 100e6, monthly: 5e6, annualRate: 0.08, years: 15 });
  near(r.value, expected, 1e-2);
  near(r.invested, 100e6 + 5e6 * 180);
  near(r.interest, r.value - r.invested);
  near(r.byYear[14].value, r.value);
});

test("futureValue: lãi suất 0, số năm 0, đầu vào rác", () => {
  near(F.futureValue({ principal: 10, monthly: 1, annualRate: 0, years: 2 }).value, 34);
  const zero = F.futureValue({ principal: 10, monthly: 1, annualRate: 0.1, years: 0 });
  assert.deepEqual([zero.value, zero.invested, zero.byYear.length], [10, 10, 0]);
  const junk = F.futureValue({ principal: "abc", monthly: undefined, annualRate: null, years: -3 });
  assert.deepEqual([junk.value, junk.invested, junk.interest], [0, 0, 0]);
});

test("monthlyNeeded là phép ngược của futureValue", () => {
  const need = F.monthlyNeeded({ target: 2000e6, principal: 100e6, annualRate: 0.08, years: 15 });
  const back = F.futureValue({ principal: 100e6, monthly: need, annualRate: 0.08, years: 15 });
  near(back.value, 2000e6, 1);
  assert.equal(F.monthlyNeeded({ target: 100e6, principal: 200e6, annualRate: 0.05, years: 5 }), 0);   // đã đủ
  near(F.monthlyNeeded({ target: 120, principal: 0, annualRate: 0, years: 1 }), 10);                   // lãi suất 0: chia đều
});

test("realRate theo công thức Fisher", () => {
  near(F.realRate(0.06, 0.04), 1.06 / 1.04 - 1);
  near(F.realRate(0.06, 0.04), 0.019230769, 1e-9);            // ≈ 1,9%, khớp bài "Lạm phát và lãi suất thực"
  near(F.realRate(0.03, 0.05), -0.019047619, 1e-9);
});

test("cagr và các đầu vào không hợp lệ", () => {
  near(F.cagr(100, 200, 10), Math.pow(2, 0.1) - 1);
  near(F.cagr(100, 100, 2), 0);                               // tăng 100% rồi giảm 50%: hoà vốn
  for (const bad of [[0, 1, 1], [1, 0, 1], [1, 2, 0], [-1, 2, 1], [NaN, 2, 1]]) assert.equal(F.cagr(...bad), null);
});

test("xirr khớp ví dụ trong tài liệu hàm XIRR của Microsoft Excel", () => {
  const flows = [[day("2008-01-01"), -10000], [day("2008-03-01"), 2750], [day("2008-10-30"), 4250],
    [day("2009-02-15"), 3250], [day("2009-04-01"), 2750]];
  near(F.xirr(flows), 0.373362535, 1e-8);
  near(F.xirr(flows.slice().reverse()), 0.373362535, 1e-8);   // không phụ thuộc thứ tự
});

test("xirr: một năm tròn và các trường hợp không xác định", () => {
  near(F.xirr([[0, -100], [365, 110]]), 0.10, 1e-9);
  near(F.xirr([[0, -100], [365, 50]]), -0.50, 1e-9);
  assert.equal(F.xirr([[0, -100]]), null);
  assert.equal(F.xirr([[0, -100], [365, -5]]), null);         // không có dòng thu về
  assert.equal(F.xirr([[0, 100], [365, 5]]), null);           // không có dòng bỏ ra
  assert.equal(F.xirr([[10, -100], [10, 120]]), null);        // cùng ngày
});

test("dca: ví dụ tính tay", () => {
  // Giá đầu các tháng: 10, 20, 25; định giá ngày 15/3 tại 25. Mỗi tháng mua 100.
  const t = [day("2024-01-02"), day("2024-01-20"), day("2024-02-01"), day("2024-03-01"), day("2024-03-15")];
  const v = [10, 12, 20, 25, 25];
  const r = F.dca(t, v, 100);
  assert.equal(r.n, 3);
  near(r.invested, 300);
  near(r.value, (100 / 10 + 100 / 20 + 100 / 25) * 25);       // 19 đơn vị × 25 = 475
  near(r.avgCost, 300 / 19);
  near(r.lumpValue, 300 / 10 * 25);                           // bỏ cả 300 ngay từ đầu
  near(r.totalReturn, 475 / 300 - 1);
  assert.equal(r.first, t[0]);
  assert.equal(r.last, t[4]);
  assert.equal(r.path.length, 5);
  assert.deepEqual(r.path[1], [t[1], 100, 10 * 12]);
});

test("dca: phí mua, mốc bắt đầu, lần mua cuối trùng ngày định giá", () => {
  const t = [day("2024-01-31"), day("2024-02-29"), day("2024-03-31")], v = [10, 10, 10];
  const r = F.dca(t, v, 100, { feeRate: 0.01 });
  assert.equal(r.n, 2);                                       // quan sát cuối chỉ dùng để định giá
  near(r.value, 198);
  near(r.totalReturn, -0.01);
  near(r.lumpReturn, -0.01);
  const late = F.dca(t, v, 100, { from: day("2024-02-01") });
  assert.equal(late.n, 1);
  assert.equal(late.first, t[1]);
  assert.equal(F.dca(t.slice(0, 1), v.slice(0, 1), 100), null);
  assert.equal(F.dca(t, v, 0), null);
  assert.equal(F.dca(t, [0, -1, 10], 100), null);             // giá không hợp lệ bị bỏ → còn 1 quan sát
});

test("tradeResult: phí hai chiều, thuế trên giá trị bán, giá hoà vốn", () => {
  const r = F.tradeResult({ buyPrice: 50000, sellPrice: 55000, qty: 1000, feeRate: 0.0015, taxRate: 0.001 });
  near(r.buyValue, 50e6); near(r.sellValue, 55e6);
  near(r.fees, 157500); near(r.tax, 55000);
  near(r.net, 5e6 - 157500 - 55000);                          // 4.787.500 đ
  near(r.netPct, (55e6 - 82500 - 55000) / (50e6 + 75000) - 1);
  const be = F.tradeResult({ buyPrice: 50000, sellPrice: r.breakeven, qty: 1000, feeRate: 0.0015, taxRate: 0.001 });
  near(be.net, 0, 1e-6);                                      // bán đúng giá hoà vốn thì lãi/lỗ bằng 0
  const loss = F.tradeResult({ buyPrice: 50000, sellPrice: 45000, qty: 1000, feeRate: 0.0015, taxRate: 0.001 });
  near(loss.tax, 45000);                                      // lỗ vẫn nộp thuế bán
  assert.equal(F.tradeResult({}).netPct, null);
});

test("maxDrawdown", () => {
  const r = F.maxDrawdown([100, 120, 90, 110, 60, 130]);
  near(r.mdd, 60 / 120 - 1);
  assert.deepEqual([r.peakIdx, r.troughIdx], [1, 4]);
  assert.equal(F.maxDrawdown([1, 2, 3]).mdd, 0);
  assert.equal(F.maxDrawdown([]).mdd, 0);
});

test("asOf tìm quan sát gần nhất không vượt quá ngày hỏi", () => {
  const t = [10, 20, 30], v = [1, 2, 3];
  assert.equal(F.asOf(t, v, 9), null);
  assert.equal(F.asOf(t, v, 10), 1);
  assert.equal(F.asOf(t, v, 25), 2);
  assert.equal(F.asOf(t, v, 99), 3);
  assert.equal(F.asOf([], [], 5), null);
});

test("portfolioSummary và rebalance", () => {
  const s = F.portfolioSummary([
    { cls: "Cổ phiếu", qty: 100, cost: 20000, price: 30000 },
    { cls: "Cổ phiếu", qty: 50, cost: 40000, price: 20000 },
    { cls: "Vàng", qty: 2, cost: 80e6, price: 100e6 },
    { cls: "Tiền gửi", qty: "abc", cost: 1, price: 1 }]);
  near(s.total, 3e6 + 1e6 + 200e6);
  near(s.cost, 2e6 + 2e6 + 160e6);
  near(s.pnl, 40e6);
  near(s.pnlPct, 204 / 164 - 1);
  near(s.byClass["Cổ phiếu"].weight + s.byClass["Vàng"].weight + s.byClass["Tiền gửi"].weight, 1);
  const reb = F.rebalance(s.byClass, { "Cổ phiếu": 0.5, "Vàng": 0.3, "Quỹ mở": 0.2 }, s.total);
  assert.equal(reb[0].cls, "Vàng");                           // thừa nhiều nhất đứng đầu
  near(reb.reduce((a, x) => a + x.diffValue, 0), 0, 1e-3);    // tổng chênh lệch bằng 0 khi mục tiêu cộng đủ 100%
  near(reb.find((x) => x.cls === "Quỹ mở").diffValue, -0.2 * s.total);
  const empty = F.portfolioSummary([]);
  assert.deepEqual([empty.total, empty.pnlPct], [0, null]);
});

test("monthKey phân biệt tháng theo giờ UTC", () => {
  assert.equal(F.monthKey(day("2024-01-31")) + 1, F.monthKey(day("2024-02-01")));
  assert.equal(F.monthKey(day("2023-12-31")) + 1, F.monthKey(day("2024-01-01")));
});
