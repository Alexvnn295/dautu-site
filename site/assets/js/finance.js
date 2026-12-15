// Các phép tính tài chính thuần (không đụng DOM) dùng cho công cụ và danh mục.
// Cùng công thức với src/dautu/analytics/core.py; hai bên được đối chiếu tự động bằng tests/fixtures/calc_cases.json.
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.DTFinance = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var DAY_MS = 86400000;

  function monthKey(dayNum) {
    var d = new Date(dayNum * DAY_MS);
    return d.getUTCFullYear() * 12 + d.getUTCMonth();
  }

  // Lãi suất tháng tương đương với lãi suất năm (ghép lãi): (1 + r)^(1/12) − 1
  function monthlyRate(annualRate) {
    return Math.pow(1 + annualRate, 1 / 12) - 1;
  }

  // Giá trị tương lai của vốn ban đầu + khoản góp cuối mỗi tháng, kèm bảng theo từng năm.
  function futureValue(o) {
    var principal = +o.principal || 0, monthly = +o.monthly || 0, years = Math.max(0, Math.floor(+o.years || 0));
    var rm = monthlyRate(+o.annualRate || 0), value = principal, invested = principal, byYear = [];
    for (var y = 1; y <= years; y++) {
      for (var m = 0; m < 12; m++) { value = value * (1 + rm) + monthly; invested += monthly; }
      byYear.push({ year: y, invested: invested, value: value, interest: value - invested });
    }
    return { value: value, invested: invested, interest: value - invested, byYear: byYear };
  }

  // Cần góp bao nhiêu mỗi tháng để đạt mục tiêu sau N năm.
  function monthlyNeeded(o) {
    var n = Math.max(1, Math.round((+o.years || 0) * 12)), rm = monthlyRate(+o.annualRate || 0);
    var fvPrincipal = (+o.principal || 0) * Math.pow(1 + rm, n);
    var gap = (+o.target || 0) - fvPrincipal;
    if (gap <= 0) return 0;
    return Math.abs(rm) < 1e-12 ? gap / n : gap * rm / (Math.pow(1 + rm, n) - 1);
  }

  // Lãi suất thực sau lạm phát (công thức Fisher).
  function realRate(nominal, inflation) {
    return (1 + nominal) / (1 + inflation) - 1;
  }

  function cagr(v0, v1, years) {
    if (!(v0 > 0) || !(v1 > 0) || !(years > 0)) return null;
    return Math.pow(v1 / v0, 1 / years) - 1;
  }

  function xnpv(rate, flows) {
    var d0 = flows[0][0], s = 0;
    for (var i = 0; i < flows.length; i++) s += flows[i][1] / Math.pow(1 + rate, (flows[i][0] - d0) / 365);
    return s;
  }

  // Tỷ suất hoàn vốn nội bộ quy năm. flows = [[số ngày, số tiền], …]; âm = bỏ ra, dương = thu về.
  function xirr(flows) {
    var fl = flows.slice().sort(function (a, b) { return a[0] - b[0]; });
    var neg = false, pos = false;
    fl.forEach(function (f) { if (f[1] < 0) neg = true; if (f[1] > 0) pos = true; });
    if (fl.length < 2 || !neg || !pos || fl[fl.length - 1][0] === fl[0][0]) return null;
    var lo = -0.9999, hi = 10, fLo = xnpv(lo, fl), fHi = xnpv(hi, fl);
    while (fLo * fHi > 0 && hi < 1e6) { hi *= 10; fHi = xnpv(hi, fl); }
    if (fLo * fHi > 0) return null;
    for (var i = 0; i < 200; i++) {
      var mid = (lo + hi) / 2, fMid = xnpv(mid, fl);
      if (Math.abs(fMid) < 1e-9 || hi - lo < 1e-12) return mid;
      if (fLo * fMid <= 0) { hi = mid; fHi = fMid; } else { lo = mid; fLo = fMid; }
    }
    return (lo + hi) / 2;
  }

  // Mua định kỳ hằng tháng tại quan sát đầu tiên của mỗi tháng. t = số ngày (tăng dần), v = giá.
  function dca(t, v, amount, opts) {
    opts = opts || {};
    var from = opts.from == null ? -Infinity : opts.from, fee = +opts.feeRate || 0;
    var ts = [], vs = [];
    for (var i = 0; i < t.length; i++) if (t[i] >= from && v[i] > 0) { ts.push(t[i]); vs.push(v[i]); }
    if (ts.length < 2 || !(amount > 0)) return null;
    var buys = [], last = null;
    for (var j = 0; j < ts.length; j++) {
      var k = monthKey(ts[j]);
      if (k !== last) { buys.push(j); last = k; }
    }
    if (buys.length > 1 && buys[buys.length - 1] === ts.length - 1) buys.pop();
    var units = 0, flows = [], path = [], invested = 0, bi = 0;
    for (var p = 0; p < ts.length; p++) {
      if (bi < buys.length && buys[bi] === p) {
        units += amount * (1 - fee) / vs[p]; invested += amount; flows.push([ts[p], -amount]); bi++;
      }
      path.push([ts[p], invested, units * vs[p]]);
    }
    var lastV = vs[vs.length - 1], value = units * lastV;
    flows.push([ts[ts.length - 1], value]);
    var lump = invested * (1 - fee) / vs[buys[0]] * lastV;
    return {
      n: buys.length, invested: invested, value: value, totalReturn: value / invested - 1, xirr: xirr(flows),
      avgCost: invested * (1 - fee) / units, first: ts[buys[0]], last: ts[ts.length - 1],
      lumpValue: lump, lumpReturn: lump / invested - 1, path: path
    };
  }

  // Kết quả một vòng mua–bán cổ phiếu sau phí và thuế bán (thuế tính trên giá trị bán).
  function tradeResult(o) {
    var qty = +o.qty || 0, buy = +o.buyPrice || 0, sell = +o.sellPrice || 0, fee = +o.feeRate || 0, tax = +o.taxRate || 0;
    var buyValue = buy * qty, sellValue = sell * qty;
    var fees = (buyValue + sellValue) * fee, taxAmt = sellValue * tax;
    var cost = buyValue + buyValue * fee, proceeds = sellValue - sellValue * fee - taxAmt;
    return {
      buyValue: buyValue, sellValue: sellValue, fees: fees, tax: taxAmt, cost: cost, proceeds: proceeds,
      net: proceeds - cost, netPct: cost > 0 ? proceeds / cost - 1 : null,
      breakeven: buy * (1 + fee) / (1 - fee - tax)
    };
  }

  function maxDrawdown(values) {
    var peak = -Infinity, mdd = 0, peakIdx = 0, pk = 0, troughIdx = 0;
    for (var i = 0; i < values.length; i++) {
      if (values[i] > peak) { peak = values[i]; pk = i; }
      var dd = values[i] / peak - 1;
      if (dd < mdd) { mdd = dd; troughIdx = i; peakIdx = pk; }
    }
    return { mdd: mdd, peakIdx: peakIdx, troughIdx: troughIdx };
  }

  // Giá trị gần nhất có ngày ≤ dayNum (tìm nhị phân); null nếu trước quan sát đầu.
  function asOf(t, v, dayNum) {
    var lo = 0, hi = t.length - 1, ans = -1;
    while (lo <= hi) { var mid = (lo + hi) >> 1; if (t[mid] <= dayNum) { ans = mid; lo = mid + 1; } else hi = mid - 1; }
    return ans < 0 ? null : v[ans];
  }

  // Tổng hợp danh mục: giá trị, lãi/lỗ, tỷ trọng theo nhóm. holdings = [{cls, qty, cost, price}]
  function portfolioSummary(holdings) {
    var total = 0, cost = 0, byClass = {};
    holdings.forEach(function (h) {
      var val = (+h.qty || 0) * (+h.price || 0), c = (+h.qty || 0) * (+h.cost || 0);
      total += val; cost += c;
      var g = byClass[h.cls] || (byClass[h.cls] = { value: 0, cost: 0 });
      g.value += val; g.cost += c;
    });
    Object.keys(byClass).forEach(function (k) { byClass[k].weight = total > 0 ? byClass[k].value / total : 0; });
    return { total: total, cost: cost, pnl: total - cost, pnlPct: cost > 0 ? total / cost - 1 : null, byClass: byClass };
  }

  // Chênh lệch so với tỷ trọng mục tiêu: dương = đang thừa, âm = đang thiếu (theo số tiền).
  function rebalance(byClass, targets, total) {
    var keys = {}, out = [];
    Object.keys(byClass).forEach(function (k) { keys[k] = 1; });
    Object.keys(targets).forEach(function (k) { keys[k] = 1; });
    Object.keys(keys).forEach(function (k) {
      var w = byClass[k] ? byClass[k].weight : 0, tw = +targets[k] || 0;
      out.push({ cls: k, weight: w, target: tw, diffWeight: w - tw, diffValue: (w - tw) * total });
    });
    return out.sort(function (a, b) { return b.diffValue - a.diffValue; });
  }

  return {
    monthlyRate: monthlyRate, futureValue: futureValue, monthlyNeeded: monthlyNeeded, realRate: realRate, cagr: cagr,
    xnpv: xnpv, xirr: xirr, dca: dca, tradeResult: tradeResult, maxDrawdown: maxDrawdown, asOf: asOf,
    portfolioSummary: portfolioSummary, rebalance: rebalance, monthKey: monthKey
  };
});
