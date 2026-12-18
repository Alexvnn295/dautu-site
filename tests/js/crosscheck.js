// Nhận các ca tính từ stdin (JSON), chạy bằng finance.js và in kết quả để pytest đối chiếu với bản Python.
"use strict";
const F = require("../../site/assets/js/finance.js");
let raw = "";
process.stdin.on("data", (c) => { raw += c; });
process.stdin.on("end", () => {
  const cases = JSON.parse(raw);
  const out = {
    xirr: cases.xirr.map((flows) => F.xirr(flows)),
    dca: cases.dca.map((c) => {
      const r = F.dca(c.t, c.v, c.amount, { from: c.from, feeRate: c.fee });
      return r && { n: r.n, invested: r.invested, value: r.value, total_return: r.totalReturn, xirr: r.xirr,
        avg_cost: r.avgCost, first: r.first, last: r.last, lump_value: r.lumpValue, lump_return: r.lumpReturn };
    }),
    mdd: cases.mdd.map((v) => F.maxDrawdown(v).mdd),
    asof: cases.asof.map((c) => F.asOf(c.t, c.v, c.day)),
    cagr: cases.cagr.map((c) => F.cagr(c.v0, c.v1, c.years)),
    fv: cases.fv.map((c) => F.futureValue(c).value),
  };
  process.stdout.write(JSON.stringify(out));
});
