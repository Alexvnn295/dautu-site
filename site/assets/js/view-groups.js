// Sáu nhóm kênh đầu tư: chữ do bước dựng kết xuất (src/dautu/channels.py); bảng lãi suất và các công cụ tính ở trình duyệt.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, F = DT.F;
  function form(state, fields, draw) {
    return el("div", { class: "controls" }, fields.map(function (f) {
      if (f.options) return DT.field(f.label, DT.select(f.id, f.options, state[f.key], function (v) { state[f.key] = v; draw(); }));
      var i = el("input", { id: f.id, type: "number", min: "0", step: f.step, inputmode: "decimal", value: String(state[f.key]), oninput: function () { state[f.key] = Math.max(0, +i.value || 0); draw(); } });
      return DT.field(f.label, i);
    }));
  }
  function tool(lead, state, fields, view) {
    var out = el("div", { class: "stack" });
    function draw() { DT.fill(out, view(state)); }
    draw();
    return el("div", { class: "re-tool" }, [el("p", { text: lead }), form(state, fields, draw), out]);
  }
  function tiles(id, list) { return el("div", { class: "tiles", id: id }, list.map(function (t) { return DT.tile(t[0], t[1], t[2] ? el("span", { class: "muted", text: t[2] }) : null); })); }
  function tr(x) { return fmt.money(x * 1e6); }

  function rates(g) {
    var rows = Object.keys(g.rates.rows).map(function (k) { return { name: k, r: g.rates.rows[k] }; });
    return DT.table({ label: "Lãi suất gửi trực tuyến", sortKey: "t12", rows: rows, cols: [{ key: "name", label: "Ngân hàng", align: "l", val: function (r) { return r.name; }, cell: function (r) { return el("b", { text: r.name }); } }].concat(g.terms.map(function (t, i) {
      return { key: "t" + t, label: t + " tháng", val: function (r) { return r.r[i]; }, cell: function (r) { return r.r[i] == null ? "–" : fmt.num(r.r[i], 2); } };
    })) });
  }
  function deposit(g) {
    var banks = Object.keys(g.rates.rows), CAP = 350;
    return tool("Lấy lãi suất niêm yết của ngân hàng bạn chọn, trả lãi cuối kỳ.", { amount: 500, bank: g.rates.rows.Vietcombank ? "Vietcombank" : banks[0], term: "12" }, [
      { id: "dp-amount", label: "Số tiền gửi (triệu)", key: "amount", step: "10" }, { id: "dp-bank", label: "Ngân hàng", key: "bank", options: banks.slice().sort(function (a, b) { return a.localeCompare(b, "vi"); }).map(function (b) { return [b, b]; }) },
      { id: "dp-term", label: "Kỳ hạn", key: "term", options: g.terms.map(function (t) { return [String(t), t + " tháng"]; }) }], function (s) {
      var rate = g.rates.rows[s.bank][g.terms.indexOf(+s.term)];
      if (rate == null || !s.amount) return [DT.emptyState(rate == null ? "Nguồn không có lãi suất kỳ hạn này của " + s.bank + "." : "Nhập số tiền lớn hơn 0.")];
      var lai = s.amount * rate / 100 * s.term / 12, all = s.amount + lai, over = Math.max(0, all - CAP);
      return [tiles("dp-tiles", [["Lãi suất", fmt.num(rate, 2) + "%/năm"], ["Tiền lãi khi đáo hạn", tr(lai)], ["Tổng nhận", tr(all)], ["Vượt hạn mức bảo hiểm", over ? tr(over) : "Không", over ? "phần trên 350 triệu đồng gồm cả lãi" : "toàn bộ nằm trong 350 triệu đồng"]])];
    });
  }

  // Phí bảo hiểm liên kết: mỗi năm trừ phí ban đầu, trừ phí rủi ro và quản lý, phần còn lại sinh lời.
  DT.ilpPlan = function (o) {
    if (!(o.premium > 0) || !(o.years >= 1)) return null;
    var acc = 0, out = [], even = null;
    for (var y = 1; y <= Math.min(40, Math.round(o.years)); y++) {
      var fee = y === 1 ? o.fee1 : y === 2 ? o.fee2 : y <= 5 ? o.fee3 : 0;
      acc = Math.max(0, (acc + o.premium * (1 - Math.min(1, fee)) - o.charge) * (1 + o.rate));
      out.push({ year: y, paid: o.premium * y, value: acc });
      if (!even && acc >= o.premium * y) even = y;
    }
    return { rows: out, even: even, last: out[out.length - 1] };
  };
  function ilp() {
    return tool("Lấy các tỷ lệ phí trong bảng minh họa hợp đồng của bạn để thay số ví dụ. Kết quả chưa trừ phí chấm dứt hợp đồng.", { premium: 20, years: 20, fee1: 60, fee2: 40, fee3: 15, charge: 3, rate: 5 }, [
      { id: "il-p", label: "Phí đóng mỗi năm (triệu)", key: "premium", step: "1" }, { id: "il-y", label: "Số năm đóng", key: "years", step: "1" }, { id: "il-f1", label: "Phí ban đầu năm 1 (%)", key: "fee1", step: "5" }, { id: "il-f2", label: "Phí ban đầu năm 2 (%)", key: "fee2", step: "5" },
      { id: "il-f3", label: "Phí ban đầu năm 3–5 (%)", key: "fee3", step: "5" }, { id: "il-c", label: "Phí rủi ro và quản lý mỗi năm (triệu)", key: "charge", step: "0.5" }, { id: "il-r", label: "Lợi suất quỹ (%/năm)", key: "rate", step: "0.5" }], function (s) {
      var r = DT.ilpPlan({ premium: s.premium, years: s.years, fee1: s.fee1 / 100, fee2: s.fee2 / 100, fee3: s.fee3 / 100, charge: s.charge, rate: s.rate / 100 });
      if (!r) return [DT.emptyState("Nhập phí đóng và số năm lớn hơn 0.")];
      var t = function (k) { return r.rows.map(function (x) { return x[k]; }); };
      return [tiles("il-tiles", [["Tổng phí đã đóng", tr(r.last.paid)], ["Giá trị tài khoản cuối kỳ", tr(r.last.value)], ["Năm tài khoản bằng số đã đóng", r.even ? "Năm " + r.even : "Chưa tới", r.even ? "" : "trong " + r.rows.length + " năm"], ["Giá trị sau 3 năm", r.rows[2] ? tr(r.rows[2].value) : "—", r.rows[2] ? "đã đóng " + tr(r.rows[2].paid) : ""]]),
        DT.barFigure({ title: "Đã đóng và giá trị tài khoản", sub: "Theo số bạn nhập, triệu đồng", height: 280, yFmt: function (v) { return fmt.num(v, 0); }, cats: r.rows.map(function (x) { return "Năm " + x.year; }), groups: [{ name: "Đã đóng", color: 1, values: t("paid") }, { name: "Giá trị tài khoản", color: 2, values: t("value") }],
          table: function () { return { head: ["Năm", "Đã đóng", "Giá trị tài khoản"], rows: r.rows.map(function (x) { return [String(x.year), tr(x.paid), tr(x.value)]; }) }; } })];
    });
  }

  // Chi phí cố định/tháng, biên lãi gộp, doanh thu dự kiến, vốn ban đầu, tiền mặt dự phòng.
  DT.breakEven = function (o) {
    if (!(o.margin > 0) || o.margin > 1 || !(o.fixed > 0)) return null;
    var need = o.fixed / o.margin, profit = o.sales * o.margin - o.fixed, half = o.sales / 2 * o.margin - o.fixed;
    return { need: need, profit: profit, payback: profit > 0 ? o.capital / profit : null, runway: half < 0 ? o.cash / -half : null, safety: o.sales > 0 ? 1 - need / o.sales : null };
  };
  function breakeven() {
    return tool("Doanh thu phải đạt bao nhiêu thì hết lỗ, và bao lâu lấy lại vốn. Chưa tính thuế và tiền công của chính bạn, hãy cộng vào chi phí cố định nếu có.", { sales: 150, margin: 40, fixed: 45, capital: 400, cash: 150 }, [
      { id: "be-s", label: "Doanh thu tháng dự kiến (triệu)", key: "sales", step: "10" }, { id: "be-m", label: "Lãi gộp (% doanh thu)", key: "margin", step: "5" }, { id: "be-f", label: "Chi phí cố định tháng (triệu)", key: "fixed", step: "5" }, { id: "be-c", label: "Vốn ban đầu (triệu)", key: "capital", step: "50" }, { id: "be-k", label: "Tiền mặt dự phòng (triệu)", key: "cash", step: "10" }], function (s) {
      var r = DT.breakEven({ sales: s.sales, margin: s.margin / 100, fixed: s.fixed, capital: s.capital, cash: s.cash });
      if (!r) return [DT.emptyState("Nhập chi phí cố định lớn hơn 0 và lãi gộp từ trên 0 đến 100%.")];
      return [tiles("be-tiles", [["Doanh thu hòa vốn", tr(r.need) + "/tháng"], [r.profit < 0 ? "Lỗ mỗi tháng" : "Lãi mỗi tháng", tr(Math.abs(r.profit))], ["Thời gian lấy lại vốn", r.payback == null ? "Không lấy lại được" : fmt.num(r.payback, 0) + " tháng", r.payback == null ? "với doanh thu dự kiến" : ""], ["Trụ được nếu doanh thu còn một nửa", r.runway == null ? "Vẫn không lỗ" : fmt.num(r.runway, 1) + " tháng", "nhờ tiền mặt dự phòng"]])];
    });
  }
  DT.leverageLoss = function (o) {
    if (!(o.capital > 0) || !(o.lev >= 1)) return null;
    return { size: o.capital * o.lev, loss: Math.min(o.capital, o.capital * o.lev * o.move), wipe: 1 / o.lev };
  };
  function leverage() {
    return tool("Với đòn bẩy, một thay đổi nhỏ của tỷ giá thành khoản lỗ lớn trên vốn thật.", { capital: 50, lev: 100, move: 0.5 }, [{ id: "lv-c", label: "Vốn của bạn (triệu)", key: "capital", step: "10" }, { id: "lv-l", label: "Đòn bẩy (1:…)", key: "lev", step: "10" }, { id: "lv-m", label: "Tỷ giá đi ngược (%)", key: "move", step: "0.1" }], function (s) {
      var r = DT.leverageLoss({ capital: s.capital, lev: s.lev, move: s.move / 100 });
      if (!r) return [DT.emptyState("Nhập vốn lớn hơn 0 và đòn bẩy từ 1 trở lên.")];
      return [tiles("lv-tiles", [["Giá trị vị thế", tr(r.size)], ["Khoản lỗ", tr(r.loss)], ["Còn lại", tr(s.capital - r.loss)], ["Mất sạch vốn khi đi ngược", fmt.pct(r.wipe, 2, false)]])];
    });
  }
  function securities() {
    var box = el("div"), links = [["co-phieu", "Bộ lọc cổ phiếu", "stocks"], ["danh-gia-thi-truong", "Đánh giá thị trường", "weekly"], ["quy-mo", "Quỹ mở", "funds"], ["danh-muc", "Sổ danh mục của tôi", null]].filter(function (l) { return !l[2] || !DT.isHidden(l[2]); });
    function draw() {
      var b = DT.market && (DT.market.board || DT.market), ix = (b && b.indices) || [];
      DT.fill(box, [ix.length ? tiles("sec-tiles", ix.map(function (x) { return [x.name, fmt.num(x.last, 2), fmt.pct(x.chg_1d, 2) + " trong phiên" + (x.ytd == null ? "" : ", " + fmt.pct(x.ytd, 1) + " từ đầu năm")]; })) : null, el("p", { class: "ch-links" }, links.map(function (l) { return el("a", { href: "#" + l[0], text: l[1] }); }))]);
    }
    draw(); DT.liveListeners.push(draw);
    return box;
  }
  function crypto() {
    var c = DT.meta && DT.meta.crypto;
    return el("div", {}, c ? [el("p", { text: c.summary }), el("p", { class: "ch-links" }, el("a", { href: "#crypto", text: "Xem thị trường crypto" }))] : [el("p", { class: "muted", text: "Mục crypto mở khi có dữ liệu." })]);
  }
  var SLOT = { rates: rates, deposit: deposit, securities: securities, ilp: ilp, breakeven: breakeven, leverage: leverage, crypto: crypto };

  DT.views.groups = function (slug) {
    return DT.loadAll(["groups", "market"]).then(function (r) {
      var g = r[0], hub = slug === "kenh", p = hub ? g.hub : g.pages[slug];
      if (!p) throw new Error("không có trang " + slug);
      if (!DT.market) DT.market = r[1];
      var body = el("div", { class: "prose weekly realty" + (hub ? " ch-hub" : ""), html: p.html });
      body.querySelectorAll(".re-toc a").forEach(function (x) {
        x.addEventListener("click", function (ev) { ev.preventDefault(); var t = body.querySelector(x.getAttribute("href")); if (t) t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); });
      });
      body.querySelectorAll("[data-slot]").forEach(function (x) { x.replaceChildren(SLOT[x.getAttribute("data-slot")](g)); });
      return el("section", { class: "view" }, [hub ? null : el("p", { class: "small" }, el("a", { href: "#kenh", text: "‹ Sáu nhóm kênh đầu tư" })), el("header", {}, [el("h1", { text: p.title }), el("p", { class: "lede", text: p.summary })]), body,
        el("p", { class: "note", text: "Cập nhật " + fmt.date(p.updated) + "." })]);
    });
  };
  DT.groupsCard = function () {
    var m = DT.meta && DT.meta.groups;
    if (!m) return null;
    return el("section", { class: "sec", id: "groups-card" }, [el("h2", { text: "Sáu nhóm kênh đầu tư" }), el("div", { class: "rv-grid" }, m.filter(function (x) { return !x.need || !DT.isHidden(x.need); }).map(function (x) {
      return el("a", { href: "#" + x.slug, class: "ch-card" }, [el("b", { text: x.name }), el("span", { text: x.text }), el("span", { text: "Dao động: " + x.swing.charAt(0).toLowerCase() + x.swing.slice(1) })]);
    })), el("p", {}, el("a", { href: "#kenh", text: "So sánh sáu nhóm" }))]);
  };
})();
