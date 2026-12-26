// Crypto: nội dung do bước dựng kết xuất (src/dautu/crypto.py); bảng giá đang chạy, biểu đồ và công cụ thử sức chịu rủi ro ở trình duyệt.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  DT.cryptoLive = null; DT.cryptoListeners = [];

  // Giá mới nhất của một đồng: giá đang chạy nếu có, không thì giá đóng cửa trong meta.
  DT.cryptoNow = function (sym) {
    var L = DT.cryptoLive, m = DT.meta && DT.meta.crypto;
    if (!m) return null;
    if (L && L.px[sym]) return { price: L.px[sym][0], chg: L.px[sym][1], live: true };
    return sym === "BTC" ? { price: m.btc.price, chg: m.btc.chg, live: false } : null;
  };
  DT.startCrypto = function (onPrice) {
    if (!document.documentElement.getAttribute("data-live") || DT.isHidden("crypto") || !window.fetch) return;
    var timer = null, fails = 0, last = 0, busy = false;
    function gap() { return (/^#crypto/.test(location.hash) ? 30 : 120) * Math.pow(2, fails); }                          // ngoài mục Crypto thì hỏi thưa hơn
    function plan() { clearTimeout(timer); if (!document.hidden && fails < 4) timer = setTimeout(tick, Math.max(1, gap() - (Date.now() - last) / 1000) * 1000); }
    function tick() {
      if (busy) return;
      busy = true; last = Date.now();
      fetch("api/crypto", { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(function (L) {
        fails = 0; DT.cryptoLive = L; onPrice();
        DT.cryptoListeners.slice().forEach(function (fn) { try { fn(); } catch (e) { /* một khối lỗi không chặn khối khác */ } });
      }).catch(function () { fails++; }).then(function () { busy = false; plan(); });
    }
    document.addEventListener("visibilitychange", function () { if (document.hidden) clearTimeout(timer); else { if (fails >= 4) fails = 0; plan(); } });
    window.addEventListener("hashchange", plan);
    tick();
  };
  function clock(at) { var d = new Date(Date.parse(at) + 7 * 3600e3).toISOString(); return d.slice(11, 16) + " ngày " + d.slice(8, 10) + "/" + d.slice(5, 7); }
  function usd(x) { if (x == null) return "—"; return x >= 1000 ? fmt.num(x, 0) : x >= 1 ? fmt.num(x, 2) : new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 4, maximumFractionDigits: 4 }).format(x); }
  function rate() { var m = DT.market, b = m && (m.board || m), u = b && b.spot && b.spot.usd; return u ? u.sell : null; }

  // Phủ giá đang chạy lên dòng của bảng. Cột 7, 30 ngày giữ theo giá đóng cửa; từ đầu năm và khoảng cách đỉnh tính lại theo giá mới.
  DT.cryptoRow = function (r, L) {
    var x = L && L.px[r.symbol];
    if (!x) return r;
    var k = x[0] / r.price, high = Math.max(r.high, x[0]);
    return Object.assign({}, r, { price: x[0], cap: r.cap == null ? null : r.cap * k, off_high: x[0] / high - 1,
      ret: Object.assign({}, r.ret, { "1D": x[1], YTD: r.ret.YTD == null ? null : (1 + r.ret.YTD) * k - 1 }) });
  };

  function priceTable(d) {
    var cur = "usd", group = "", note = el("p", { class: "small muted", id: "crypto-at" }), box = el("div");
    var cell = function (k) { return { key: k, val: function (r) { return r.ret[k]; }, cell: function (r) { return DT.delta(r.ret[k], 1); } }; };
    var tbl = DT.table({ label: "Bảng giá crypto", sortKey: "cap", rows: [], cols: [
      { key: "name", label: "Đồng", align: "l", val: function (r) { return r.name; }, cell: function (r) { return el("span", { class: "cr-name", title: r.about }, [el("b", { text: r.name }), el("small", { text: r.symbol })]); } },
      { key: "price", label: "Giá", val: function (r) { return r.price; }, cell: function (r) { return cur === "usd" ? usd(r.price) : fmt.money(r.price * rate()); } },
      Object.assign(cell("1D"), { label: "24 giờ" }), Object.assign(cell("7D"), { label: "7 ngày" }), Object.assign(cell("30D"), { label: "30 ngày" }), Object.assign(cell("YTD"), { label: "Từ đầu năm" }),
      { key: "off", label: "So với đỉnh", title: "Giá đóng cửa cao nhất trong khoảng 1.000 ngày", val: function (r) { return r.off_high; }, cell: function (r) { return DT.delta(r.off_high, 0, { arrow: false }); } },
      { key: "vol", label: "Biến động 1 năm", title: "Độ lệch chuẩn lợi nhuận ngày, quy ra năm", val: function (r) { return r.vol; }, cell: function (r) { return fmt.pct(r.vol, 0, false); } },
      { key: "cap", label: "Vốn hóa (tỷ USD)", val: function (r) { return r.cap; }, cell: function (r) { return r.cap == null ? "—" : fmt.num(r.cap, 1); } }] });
    function draw() {
      var L = DT.cryptoLive;
      tbl.update(d.rows.filter(function (r) { return !group || r.group === group; }).map(function (r) { return DT.cryptoRow(r, L); }));
      note.textContent = (L ? "Giá lúc " + clock(L.at) + ", tự làm mới mỗi 30 giây, nguồn " + L.source + ". Cột 7 và 30 ngày tính đến hết ngày " + fmt.date(d.asof) + "." : "Giá đóng cửa ngày " + fmt.date(d.asof) + ".") +
        (cur === "vnd" ? " Quy đổi theo giá bán USD của ngân hàng, " + fmt.num(rate(), 0) + " ₫." : "");
    }
    var chips = [DT.chips([["", "Tất cả"]].concat(["Thanh toán", "Nền tảng", "Ứng dụng"].map(function (g) { return [g, g]; })), "", function (v) { group = v; draw(); }, "Nhóm")];
    if (rate()) chips.push(DT.chips([["usd", "USD"], ["vnd", "VND"]], "usd", function (v) { cur = v; draw(); }, "Đơn vị giá"));
    DT.fill(box, [el("div", { class: "cr-bar" }, chips), note, tbl]);
    draw(); DT.cryptoListeners.push(draw);
    return box;
  }

  function compare(d, S) {
    var pick = ["BTC", "ETH", "SOL"], span = 365, fig = el("div"), list = el("div", { class: "cr-pick", role: "group", "aria-label": "Chọn tối đa 4 đồng" });
    var names = {}; d.rows.forEach(function (r) { names[r.symbol] = r.name; });
    var colors = {}; pick.forEach(function (s, i) { colors[s] = i + 1; });
    var end = Math.round(Date.parse(d.asof) / DT.DAY), ytd = end - Math.round(Date.UTC(+d.asof.slice(0, 4) - 1, 11, 31) / DT.DAY);
    function part(s, n) { var v = S.series[s]; n = Math.min(n, v.length - 1); return { t: Array.from({ length: n + 1 }, function (_, i) { return end - n + i; }), raw: v.slice(-n - 1) }; }
    function draw() {
      var n = Math.min.apply(null, pick.map(function (s) { return S.series[s].length - 1; }).concat([span]));
      var ser = pick.map(function (s) { var p = part(s, n); return { name: names[s], color: colors[s], t: p.t, v: p.raw.map(function (x) { return x / p.raw[0] * 100; }) }; });
      var all = [].concat.apply([], ser.map(function (s) { return s.v; })), log = Math.max.apply(null, all) / Math.min.apply(null, all) > 8;      // chênh ít thì thang thường dễ đọc hơn
      DT.fill(fig, [DT.lineFigure({ title: "100 USD bỏ vào mỗi đồng từ " + fmt.day(end - n), sub: "Giá đóng cửa ngày" + (log ? ", thang logarit" : "") + ", chưa trừ phí và thuế", log: log, height: 320, endLabels: true, refLine: 100, series: ser,
        yFmt: function (v) { return fmt.num(v, 0); }, tipFmt: function (v) { return fmt.num(v, 1) + " USD"; },
        table: function () { return { head: ["Đồng", "Hiện còn (USD)", "Thay đổi"], rows: ser.map(function (s) { var x = s.v[s.v.length - 1]; return [s.name, fmt.num(x, 1), fmt.pct(x / 100 - 1, 1)]; }) }; } })]);
    }
    function pills() {
      DT.fill(list, d.rows.map(function (r) {
        var on = pick.indexOf(r.symbol) >= 0;
        return el("button", { type: "button", "aria-pressed": String(on), title: r.name, text: r.symbol, disabled: !on && pick.length >= 4, onclick: function () {
          if (on) { if (pick.length > 1) { pick = pick.filter(function (x) { return x !== r.symbol; }); delete colors[r.symbol]; } }
          else { pick.push(r.symbol); colors[r.symbol] = [1, 2, 3, 4].filter(function (c) { return Object.keys(colors).every(function (k) { return colors[k] !== c; }); })[0]; }
          pills(); draw();
          var again = list.querySelector('[title="' + r.name + '"]'); if (again) again.focus();
        } });
      }));
    }
    pills(); draw();
    return el("div", {}, [DT.chips([["90", "90 ngày"], [String(ytd), "Từ đầu năm"], ["365", "1 năm"], ["999", "1.000 ngày"]], "365", function (v) { span = +v; draw(); }, "Khoảng thời gian"),
      el("p", { class: "small muted", text: "Chọn tối đa 4 đồng để so." }), list, fig]);
  }
  function monthly(d) {
    return DT.barFigure({ title: "Bitcoin tăng, giảm mỗi tháng", sub: "Tháng gần nhất tính đến " + fmt.date(d.asof), polarity: true, height: 280, yFmt: function (v) { return fmt.pct(v, 0); }, cats: d.months.map(function (m) { return m.label; }),
      groups: [{ name: "Bitcoin", color: 1, values: d.months.map(function (m) { return m.chg; }) }], table: function () { return { head: ["Tháng", "Thay đổi"], rows: d.months.map(function (m) { return [m.label, fmt.pct(m.chg, 1)]; }) }; } });
  }

  // Tổng tài sản, tỷ trọng crypto, mức giảm → tiền mất, phần trăm tài sản mất, mức tăng cần có để về vốn (hàm thuần, có kiểm thử).
  DT.cryptoStress = function (o) {
    if (!(o.total > 0) || !(o.share > 0) || o.share > 1 || !(o.drop > 0) || o.drop >= 1) return null;
    return { held: o.total * o.share, lost: o.total * o.share * o.drop, ofTotal: o.share * o.drop, recover: 1 / (1 - o.drop) - 1 };
  };
  function stress(d) {
    var s = { total: 500, share: 5, sym: "BTC" }, out = el("div");
    function num(id, k, step) { var i = el("input", { id: id, type: "number", min: "0", step: step, inputmode: "decimal", value: String(s[k]), oninput: function () { s[k] = +i.value || 0; draw(); } }); return i; }
    function draw() {
      var r = d.rows.filter(function (x) { return x.symbol === s.sym; })[0], w = r.drawdown, v = DT.cryptoStress({ total: s.total, share: s.share / 100, drop: -w.x });
      if (!v) { DT.fill(out, [DT.emptyState("Nhập tổng tài sản lớn hơn 0 và tỷ trọng từ trên 0 đến 100%.")]); return; }
      DT.fill(out, [el("div", { class: "tiles", id: "stress-tiles" }, [DT.tile("Tiền đang để trong " + r.name, fmt.money(v.held * 1e6)), DT.tile("Mất khi nhịp giảm lặp lại", fmt.money(v.lost * 1e6)),
        DT.tile("Tính trên tổng tài sản", fmt.pct(-v.ofTotal, 1)), DT.tile("Cần tăng để về vốn", fmt.pct(v.recover, 0))]),
      el("p", { class: "note", text: "Nhịp giảm sâu nhất của " + r.name + " trong khoảng 1.000 ngày: " + fmt.pct(w.x, 0) + ", từ " + fmt.date(w.from) + " đến " + fmt.date(w.to) + ". Lần sau có thể sâu hơn." })]);
    }
    draw();
    return el("div", { class: "re-tool" }, [el("p", { text: "Nếu nhịp giảm sâu nhất đã từng xảy ra lặp lại, bạn mất bao nhiêu? Thay các con số ví dụ bằng số của bạn; trang không lưu lại." }),
      el("div", { class: "controls" }, [DT.field("Tổng tài sản (triệu)", num("cs-total", "total", "50")), DT.field("Tỷ trọng crypto (%)", num("cs-share", "share", "1")),
        DT.field("Đồng", DT.select("cs-sym", d.rows.map(function (r) { return [r.symbol, r.name]; }), s.sym, function (v) { s.sym = v; draw(); }))]), out]);
  }

  function tileList(tiles) {
    var dl = el("dl", { class: "re-tiles" });
    function draw() {
      DT.fill(dl, tiles.map(function (t) {
        var x = t.symbol && DT.cryptoLive && DT.cryptoLive.px[t.symbol], dir = x ? x[1] : t.dir;
        return el("div", {}, [el("dt", { text: t.label }), el("dd", {}, [el("b", { text: x ? usd(x[0]) : t.value }), " " + t.unit]), el("dd", { class: dir > 0 ? "up" : dir < 0 ? "down" : "muted", text: x ? fmt.pct(x[1], 1) + " trong 24 giờ" : t.change })]);
      }));
    }
    draw(); DT.cryptoListeners.push(draw);
    return dl;
  }

  DT.views.crypto = function () {
    return DT.loadAll(["crypto", "market"]).then(function (r) {
      var d = r[0], body = el("div", { class: "prose weekly realty crypto", html: d.html }), slot = function (k) { return body.querySelector('[data-slot="' + k + '"]'); };
      body.querySelectorAll(".re-toc a").forEach(function (x) {
        x.addEventListener("click", function (ev) { ev.preventDefault(); var t = body.querySelector(x.getAttribute("href")); if (t) t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); });
      });
      if (!DT.market) DT.market = r[1];
      slot("tiles").replaceWith(tileList(DT.meta.crypto.tiles));
      slot("table").replaceChildren(priceTable(d));
      slot("tools").replaceChildren(stress(d));
      var ch = slot("charts");
      ch.replaceChildren(monthly(d));
      DT.load("crypto_series").then(function (S) { ch.insertBefore(compare(d, S), ch.firstChild); }).catch(function () { ch.insertBefore(el("p", { class: "muted", text: "Chưa tải được biểu đồ so sánh. Tải lại trang để thử lại." }), ch.firstChild); });
      return el("section", { class: "view" }, [el("header", {}, [el("h1", { text: d.title }), el("p", { class: "lede", text: d.summary })]), body]);
    });
  };
  DT.cryptoCard = function () {
    var c = DT.meta && DT.meta.crypto;
    if (!c) return null;
    return el("section", { class: "sec", id: "crypto-card" }, [el("h2", { text: "Crypto" }), el("p", { text: c.summary }), tileList(c.tiles), el("p", {}, el("a", { href: "#crypto", text: "Xem thị trường crypto" }))]);
  };
})();
