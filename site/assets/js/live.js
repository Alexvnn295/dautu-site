// Số liệu trong phiên: hỏi /api/live theo nhịp máy chủ báo, chỉ khi thẻ đang mở. Phủ lên giá đóng cửa của bản dựng.
// Không gửi gì về người xem. Máy chủ không trả lời thì trang giữ nguyên số cuối ngày.
(function () {
  "use strict";
  var DT = window.DT, fmt = DT.fmt;
  DT.live = null; DT.liveListeners = [];

  // Trả bản sao của market với số trong phiên phủ lên (hàm thuần, có kiểm thử).
  DT.overlay = function (market, L) {
    var b = market.board;
    if (!b || !L) return market;
    var out = Object.assign({}, b), newer = L.date > b.asof && L.indices && L.indices.VNINDEX, spot = Object.assign({}, b.spot);
    if (newer) {
      out.indices = b.indices.map(function (ix) {
        var x = L.indices[ix.key];
        if (!x) return ix;
        var base = ix.ytd != null ? ix.last / (1 + ix.ytd) : null;
        return Object.assign({}, ix, { last: x.last, pts_1d: x.pts, chg_1d: x.chg, ytd: base ? x.last / base - 1 : null, live: L.time });
      });
      out.live = { date: L.date, time: L.time, open: L.open, vn: L.indices.VNINDEX };
    }
    if (L.xau && spot.gold_world) {
      var g = spot.gold_world, ref = g.date === L.date ? g.usd_oz - (g.chg_1d || 0) : g.usd_oz;
      spot.gold_world = Object.assign({}, g, { usd_oz: L.xau, chg_1d: Math.round((L.xau - ref) * 100) / 100, date: L.date });
      if (spot.usd && spot.usd.sell) {
        var v = L.xau * 37.5 / 31.1034768 * spot.usd.sell;
        spot.gold_world.vnd_luong = Math.round(v / 1000) * 1000;
        var dom = (L.sjc || spot.gold || {}).sell;
        if (dom) spot.gold_world.premium = Math.round((dom - v) / 1000) * 1000;
      }
    }
    if (L.sjc && spot.gold) {
      var s = spot.gold, r0 = s.date === L.date ? s.sell - (s.chg_1d || 0) : s.sell;
      spot.gold = Object.assign({}, s, { buy: L.sjc.buy, sell: L.sjc.sell, chg_1d: L.sjc.sell - r0, date: L.date });
    }
    out.spot = spot;
    return Object.assign({}, market, { board: out });
  };

  // Phủ giá trong phiên lên các dòng cổ phiếu (sửa tại chỗ: mọi trang dùng chung một mảng). Các cột dài hạn giữ theo giá đóng cửa.
  DT.overlayRows = function (data, L) {
    var n = 0;
    if (!data.rows || !L || !L.stocks || !(L.date > (data.asof || ""))) return 0;
    data.rows.forEach(function (r) {
      var x = L.stocks[r.symbol];
      if (!x) return;
      r.price = x[0]; r.chg_1d = x[1]; r.val_1d = x[2]; r.limit = x[3]; r.date = L.date; r.live = L.time; r.stale = false; n++;
    });
    if (n) data.live = { date: L.date, time: L.time, open: L.open };
    return n;
  };
  DT.liveNote = function (x) { return (x.open ? "Trong phiên " : "Chốt phiên ") + fmt.date(x.date).slice(0, 5) + (x.open ? " lúc " + x.time : ""); };

  DT.startLive = function (market, onMarket) {
    var url = document.documentElement.getAttribute("data-live"), timer = null, fails = 0, last = 0, wait = 60, busy = false;
    if (!url || !window.fetch) return;
    function plan() { clearTimeout(timer); if (!document.hidden && fails < 4) timer = setTimeout(tick, Math.max(1, wait - (Date.now() - last) / 1000) * 1000); }
    function tick() {
      if (busy) return;
      busy = true; last = Date.now();
      fetch(url, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(function (L) {
        fails = 0; wait = Math.min(900, Math.max(30, L.next || 60));
        DT.live = L;
        onMarket(DT.overlay(market, L));
        if (DT.isHidden("stocks")) return null;
        return DT.load("stocks").then(function (s) { if (DT.overlayRows(s, L)) DT.acct.setStocks(s.rows); });
      }).then(function () {
        DT.liveListeners.slice().forEach(function (fn) { try { fn(); } catch (e) { /* một khối lỗi không chặn khối khác */ } });
      }).catch(function () { fails++; wait = 60 * Math.pow(2, fails); }).then(function () { busy = false; plan(); });
    }
    document.addEventListener("visibilitychange", function () { if (document.hidden) clearTimeout(timer); else { if (fails >= 4) fails = 0; plan(); } });
    tick();
  };
})();
