// Bất động sản: nội dung quý do bước dựng kết xuất (src/dautu/realty.py); cổ phiếu theo phiên và hai công cụ tính ở trình duyệt.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, F = DT.F;
  function num(id, v, step, fn) { var i = el("input", { id: id, type: "number", step: step, min: "0", inputmode: "decimal", value: String(v), oninput: function () { fn(i.value === "" ? 0 : Math.max(0, +i.value)); } }); return i; }
  function median(a) { a = a.filter(function (x) { return x != null; }).sort(function (x, y) { return x - y; }); var n = a.length; return n ? (n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2) : null; }

  function stocks(s) {
    var kinds = [["Tất cả", null], ["Dân dụng", "Bất động sản Dân dụng"], ["Khu công nghiệp", "Bất động sản Khu công nghiệp"]], cur = null;
    var all = s.rows.filter(function (r) { return r.sector.indexOf("Bất động sản") === 0; }), box = el("div");
    function draw() {
      var rows = all.filter(function (r) { return !cur || r.sector === cur; }), g = function (k) { return median(rows.map(function (r) { return r.ret[k]; })); };
      var up = rows.filter(function (r) { return r.ret.YTD > 0; }).length;
      DT.fill(box, [
        el("div", { class: "tiles" }, [DT.tile("Thay đổi trung vị 1 tháng", fmt.pct(g("1M"), 1)), DT.tile("Thay đổi trung vị từ đầu năm", fmt.pct(g("YTD"), 1)),
          DT.tile("Tăng từ đầu năm", up + "/" + rows.length + " mã"), DT.tile("P/B trung vị", fmt.num(median(rows.map(function (r) { return r.pb; })), 2))]),
        DT.table({ label: "Cổ phiếu bất động sản", sortKey: "mcap", rows: rows, cols: [
          { key: "symbol", label: "Mã", align: "l", val: function (r) { return r.symbol; }, cell: function (r) { return el("a", { href: "#co-phieu-" + r.symbol, title: r.name }, el("b", { text: r.symbol })); } },
          { key: "price", label: "Giá (₫)", val: function (r) { return r.price; }, cell: function (r) { return fmt.num(r.price, 0); } },
          { key: "m1", label: "1 tháng", val: function (r) { return r.ret["1M"]; }, cell: function (r) { return DT.delta(r.ret["1M"], 1); } },
          { key: "ytd", label: "Từ đầu năm", val: function (r) { return r.ret.YTD; }, cell: function (r) { return DT.delta(r.ret.YTD, 1); } },
          { key: "mcap", label: "Vốn hóa (tỷ)", val: function (r) { return r.mcap; }, cell: function (r) { return r.mcap == null ? "—" : fmt.num(r.mcap, 0); } },
          { key: "pb", label: "P/B", val: function (r) { return r.pb; }, cell: function (r) { return r.pb == null ? "—" : fmt.num(r.pb, 2); } },
          { key: "de", label: "Nợ/Vốn", val: function (r) { return r.de; }, cell: function (r) { return r.de == null ? "—" : fmt.num(r.de, 2); } }] })]);
    }
    draw();
    return el("div", {}, [el("p", { text: all.length + " mã trong danh mục theo dõi, giá đến " + fmt.date(s.asof) + ", cập nhật sau mỗi phiên. Giá cổ phiếu phản ánh kỳ vọng về doanh nghiệp, không phải giá nhà." }),
      DT.chips(kinds.map(function (k) { return [k[1] || "", k[0]]; }), "", function (v) { cur = v || null; draw(); }, "Nhóm"), box]);
  }

  function loan() {
    var s = { price: 4000, share: 60, years: 25, promo: 8, months: 24, float: 13, income: 60, method: "declining" }, out = el("div", { class: "stack" });
    function draw() {
      var r = F.loanPlan({ principal: s.price * s.share / 100, months: Math.round(Math.min(40, s.years) * 12), promoRate: s.promo / 100, promoMonths: Math.round(s.months), floatRate: s.float / 100, method: s.method });
      if (!r) { out.replaceChildren(DT.emptyState("Nhập giá nhà, tỷ lệ vay và số năm lớn hơn 0.")); return; }
      var m = function (x) { return fmt.num(x, 1) + " triệu"; }, share = s.income ? r.max / s.income : null;
      DT.fill(out, [el("div", { class: "tiles", id: "loan-tiles" }, [
        DT.tile("Trả tháng đầu", m(r.first)), DT.tile("Trả cao nhất", m(r.max), el("span", { class: "muted", text: "tháng thứ " + r.maxMonth })),
        DT.tile("Tổng lãi phải trả", fmt.money(r.interest * 1e6), el("span", { class: "muted", text: "bằng " + fmt.pct(r.interest / (s.price * s.share / 100), 0, false) + " số tiền vay" })),
        share == null ? null : DT.tile("Tháng cao nhất so với thu nhập", fmt.pct(share, 0, false))]),
      DT.barFigure({ title: "Gốc và lãi trả mỗi năm", sub: "Lãi thả nổi giả định giữ nguyên tới cuối kỳ; thực tế ngân hàng điều chỉnh định kỳ", stack: true, height: 280, yFmt: function (v) { return fmt.money(v * 1e6); },
        cats: r.byYear.map(function (y) { return "Năm " + y.year; }), groups: [{ name: "Gốc", color: 1, values: r.byYear.map(function (y) { return y.principal; }) }, { name: "Lãi", color: 2, values: r.byYear.map(function (y) { return y.interest; }) }],
        table: function () { return { head: ["Năm", "Gốc", "Lãi", "Dư nợ cuối năm"], rows: r.byYear.map(function (y) { return [String(y.year)].concat([y.principal, y.interest, y.balance].map(function (v) { return fmt.money(v * 1e6); })); }) }; } })]);
    }
    function f(id, label, key, step) { return DT.field(label, num(id, s[key], step, function (v) { s[key] = v; draw(); })); }
    draw();
    return el("div", { class: "re-tool" }, [el("h3", { text: "Khoản vay mua nhà" }), el("p", { text: "Tính riêng giai đoạn ưu đãi và giai đoạn thả nổi. Các mức mặc định là ví dụ, hãy thay bằng số trong hợp đồng của bạn." }),
      el("div", { class: "controls" }, [f("ln-price", "Giá nhà (triệu)", "price", "100"), f("ln-share", "Tỷ lệ vay (%)", "share", "5"), f("ln-years", "Số năm vay", "years", "1"), f("ln-promo", "Lãi ưu đãi (%/năm)", "promo", "0.1"),
        f("ln-months", "Số tháng ưu đãi", "months", "6"), f("ln-float", "Lãi thả nổi (%/năm)", "float", "0.1"), f("ln-income", "Thu nhập tháng (triệu)", "income", "5"),
        DT.field("Cách trả", DT.select("ln-method", [["declining", "Gốc đều, lãi giảm dần"], ["annuity", "Trả đều hằng tháng"]], s.method, function (v) { s.method = v; draw(); }))]), out]);
  }

  function rent(market) {
    var dep = market && ((market.board && market.board.spot) || market.spot || {}).deposit, s = { price: 4000, rent: 12, empty: 1, cost: 10, dep: dep && dep.rate_12m ? dep.rate_12m : 6 }, out = el("div");
    function draw() {
      var r = F.rentalYield({ price: s.price, rent: s.rent, emptyMonths: s.empty, costRate: s.cost / 100 });
      if (!r) { out.replaceChildren(DT.emptyState("Nhập giá nhà và tiền thuê lớn hơn 0.")); return; }
      out.replaceChildren(el("div", { class: "tiles", id: "rent-tiles" }, [DT.tile("Tỷ suất gộp", fmt.pct(r.gross, 2, false) + "/năm"), DT.tile("Tỷ suất sau chi phí", fmt.pct(r.net, 2, false) + "/năm"),
        DT.tile("Chênh lệch với tiền gửi", fmt.num((r.net * 100 - s.dep), 2) + " điểm %"), DT.tile("Tiền thuê hòa với tiền gửi", fmt.num(r.rentFor(s.dep / 100), 1) + " triệu/tháng")]));
    }
    function f(id, label, key, step) { return DT.field(label, num(id, s[key], step, function (v) { s[key] = v; draw(); })); }
    draw();
    return el("div", { class: "re-tool" }, [el("h3", { text: "Tỷ suất cho thuê" }), el("p", { text: "So dòng tiền cho thuê với lãi tiền gửi. Chưa tính tăng hay giảm giá nhà, thuế và chi phí sửa chữa lớn." }),
      el("div", { class: "controls" }, [f("rt-price", "Giá nhà (triệu)", "price", "100"), f("rt-rent", "Tiền thuê tháng (triệu)", "rent", "0.5"), f("rt-empty", "Số tháng trống mỗi năm", "empty", "0.5"), f("rt-cost", "Chi phí (% tiền thuê)", "cost", "1"), f("rt-dep", "Lãi tiền gửi (%/năm)", "dep", "0.1")]), out]);
  }

  DT.views.realty = function () {
    return DT.loadAll(["realty", "market"]).then(function (d) {
      var a = d[0], body = el("div", { class: "prose weekly realty", html: a.html });
      body.querySelectorAll(".re-toc a").forEach(function (x) {
        x.addEventListener("click", function (ev) { ev.preventDefault(); var t = body.querySelector(x.getAttribute("href")); if (t) t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); });
      });
      body.querySelector('[data-slot="tools"]').replaceChildren(loan(), rent(d[1]));
      var slot = body.querySelector('[data-slot="stocks"]');
      if (DT.isHidden("stocks")) slot.replaceChildren(el("p", { class: "muted", text: "Bảng cổ phiếu mở khi có dữ liệu." }));
      else DT.load("stocks").then(function (s) { slot.replaceChildren(stocks(s)); }).catch(function () { slot.replaceChildren(el("p", { class: "muted", text: "Chưa tải được bảng cổ phiếu. Tải lại trang để thử lại." })); });
      return el("section", { class: "view" }, [el("header", {}, [el("h1", { text: a.title }), el("p", { class: "lede", text: a.summary })]), body]);
    });
  };
  DT.realtyCard = function () {
    var r = DT.meta && DT.meta.realty;
    if (!r) return null;
    return el("section", { class: "sec", id: "realty-card" }, [el("h2", { text: "Bất động sản, " + r.period.charAt(0).toLowerCase() + r.period.slice(1) }), el("p", { text: r.summary }),
      el("dl", { class: "re-tiles" }, r.tiles.map(function (t) { return el("div", {}, [el("dt", { text: t.label }), el("dd", {}, [el("b", { text: t.value }), " " + t.unit]), el("dd", { class: t.dir > 0 ? "up" : t.dir < 0 ? "down" : "muted", text: t.change })]); })),
      el("p", {}, el("a", { href: "#bat-dong-san", text: "Xem báo cáo bất động sản" }))]);
  };
})();
