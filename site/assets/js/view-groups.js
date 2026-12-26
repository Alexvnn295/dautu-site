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
  // ---- So sánh nhiều kênh ----------------------------------------------------
  var KEY = "dautu.compare.v1";
  function saved() { var s = DT.store.get(KEY, null); return s && typeof s === "object" ? s : {}; }
  function keep(k, v) { var s = saved(); s[k] = v; DT.store.set(KEY, s); }

  // Mức khớp = tổng (điểm × mức quan trọng) ÷ tối đa. Kênh không đủ vốn hoặc thời gian được đánh dấu, xếp cuối (hàm thuần).
  DT.fitChannels = function (items, weights, limit) {
    var total = weights.reduce(function (a, b) { return a + b; }, 0);
    if (!total) return null;
    return items.map(function (c) {
      var why = [];
      if (c.years > limit.years) why.push("thường cần từ " + fmt.num(c.years, c.years % 1 ? 1 : 0) + " năm");
      if (c.min > limit.money) why.push("vốn khởi điểm khoảng " + fmt.money(c.min * 1e6));
      return { c: c, fit: c.scores.reduce(function (a, s, i) { return a + s * weights[i]; }, 0) / (5 * total), out: why };
    }).sort(function (a, b) { return (a.out.length > 0) - (b.out.length > 0) || b.fit - a.fit; });
  };
  function fit(g) {
    var C = g.compare, n = C.criteria.length, s0 = saved().fit || {}, ok = function (x, lo, hi, d) { return typeof x === "number" && x >= lo && x <= hi ? x : d; };
    var s = { w: C.criteria.map(function (_, i) { return ok((s0.w || [])[i], 0, 5, 3); }), years: ok(s0.years, 0, 60, 3), money: ok(s0.money, 0, 1e7, 300) }, out = el("div", { id: "fit-out" });
    function draw() {
      keep("fit", s);
      var r = DT.fitChannels(C.items, s.w, s);
      if (!r) { DT.fill(out, [DT.emptyState("Đặt ít nhất một tiêu chí lớn hơn 0.")]); return; }
      DT.fill(out, [el("ol", { class: "ch-fit" }, r.map(function (x) {
        return el("li", { class: x.out.length ? "off" : "" }, [el("span", {}, [x.c.page ? el("a", { href: "#" + x.c.page, text: x.c.name }) : el("b", { text: x.c.name }), x.out.length ? el("small", { text: x.out.join(", ") }) : null]),
          el("i", {}, el("b", { style: { width: (x.fit * 100).toFixed(1) + "%" } })), el("em", { text: fmt.num(x.fit * 100, 0) + "%" })]);
      })), el("p", { class: "note", text: "Đây là mức khớp với ưu tiên bạn nhập, tính từ bảng chấm điểm công khai bên dưới, không phải lời khuyên chọn kênh nào. Kênh mờ là kênh chưa hợp với vốn hoặc thời gian bạn đặt." })]);
    }
    var rows = C.criteria.map(function (c, i) {
      var v = el("output", { for: "ft-" + c.key, text: String(s.w[i]) });
      var inp = el("input", { id: "ft-" + c.key, type: "range", min: "0", max: "5", step: "1", value: String(s.w[i]), "aria-describedby": "ft-h-" + c.key, oninput: function () { s.w[i] = +inp.value; v.textContent = inp.value; draw(); } });
      return el("div", { class: "ch-slide" }, [el("label", { for: "ft-" + c.key, text: c.name }), v, inp, el("small", { id: "ft-h-" + c.key, text: c.hint })]);
    });
    draw();
    return el("div", { class: "re-tool" }, [el("p", { text: "Kéo mỗi tiêu chí từ 0 (không quan tâm) đến 5 (rất quan trọng). Thứ tự đổi ngay theo lựa chọn của bạn." }), el("div", { class: "ch-slides" }, rows),
      form(s, [{ id: "ft-years", label: "Tiền có thể để yên (năm)", key: "years", step: "1" }, { id: "ft-money", label: "Vốn đang có (triệu)", key: "money", step: "50" }], draw), out]);
  }

  // Một kênh theo giả định: 1 đồng bỏ vào thành bao nhiêu sau n năm, và mức tăng giá cần có để bằng gửi tiết kiệm (hàm thuần).
  DT.channelPath = function (m, years, base) {
    var yr = 1 + m.gain + m.yield - m.hold, path = [1], v = 1 - m.in, i;
    for (i = 1; i <= years; i++) { v = Math.max(0, v * yr); path.push(v * (1 - m.out)); }
    var end = path[years];
    return { path: path, end: end, cagr: Math.pow(end, 1 / years) - 1, need: Math.pow(Math.pow(1 + base, years) / ((1 - m.in) * (1 - m.out)), 1 / years) - 1 - m.yield + m.hold };
  };
  function mix(g) {
    var C = g.compare, all = C.items.filter(function (c) { return c.model; }), by = {}, out = el("div", { class: "stack" }), body = el("tbody"), s0 = saved().mix || {};
    all.forEach(function (c) { by[c.key] = c; });
    var num = function (x, d) { return typeof x === "number" && isFinite(x) ? x : d; }, s = { total: num(s0.total, 1000), years: num(s0.years, 5), base: num(s0.base, C.base), rows: [] };
    function fresh(key, share) {
      var c = by[key], m = c.model, r = { key: key, share: share, yield: m.yield, in: m.in, hold: m.hold, out: m.out, drop: c.drop == null ? 30 : c.drop, gain: 0 };
      r.gain = Math.round(DT.channelPath(rate(r), years(), s.base / 100).need * 1000) / 10;                     // mặc định trung lập: vừa bằng gửi tiết kiệm
      return r;
    }
    function years() { return Math.min(40, Math.max(1, Math.round(s.years) || 1)); }
    function rate(r) { return { gain: r.gain / 100, yield: r.yield / 100, hold: r.hold / 100, in: r.in / 100, out: r.out / 100 }; }
    (Array.isArray(s0.rows) ? s0.rows : []).slice(0, 8).forEach(function (r) { if (r && by[r.key] && !s.rows.some(function (x) { return x.key === r.key; })) { var f = fresh(r.key, 0); Object.keys(f).forEach(function (k) { if (k !== "key") f[k] = num(r[k], f[k]); }); s.rows.push(f); } });
    if (!s.rows.length) s.rows = [["tiet-kiem", 40], ["quy-mo", 25], ["vang", 10], ["can-ho", 25]].filter(function (x) { return by[x[0]]; }).map(function (x) { return fresh(x[0], x[1]); });
    var COLS = [["share", "Tỷ trọng (%)", 5], ["gain", "Tăng giá mỗi năm (%)", 1], ["yield", "Tiền thuê, lãi, cổ tức (%)", 0.5], ["in", "Phí khi mua (%)", 0.1], ["hold", "Phí mỗi năm (%)", 0.1], ["out", "Phí, thuế khi bán (%)", 0.1], ["drop", "Nhịp giảm xấu (%)", 5]];

    function draw() {
      keep("mix", s);
      var n = years(), B = s.base / 100, sum = s.rows.reduce(function (a, r) { return a + r.share; }, 0);
      var P = s.rows.map(function (r) { return { r: r, c: by[r.key], p: DT.channelPath(rate(r), n, B) }; });
      var end = P.reduce(function (a, x) { return a + x.r.share / 100 * x.p.end; }, 0), loss = P.reduce(function (a, x) { return a + x.r.share / 100 * Math.min(100, x.r.drop) / 100; }, 0), save = Math.pow(1 + B, n);
      var full = Math.abs(sum - 100) < 0.5, ts = Array.from({ length: n + 1 }, function (_, i) { return Math.round(Date.UTC(new Date().getUTCFullYear() + i, 0, 1) / DT.DAY); });
      DT.fill(out, [full ? tiles("mx-tiles", [["Sau " + n + " năm", tr(s.total * end), "từ " + tr(s.total)], ["So với gửi hết tiết kiệm", Math.abs(end - save) < 0.004 ? "Ngang nhau" : (end > save ? "hơn " : "kém ") + tr(Math.abs(end - save) * s.total), fmt.num(s.base, 1) + "%/năm"],
        ["Khi mọi nhịp giảm cùng xảy ra", "−" + tr(loss * s.total), fmt.pct(-loss, 1) + " tổng tài sản"], ["Lấy ra được nhanh", fmt.pct(P.reduce(function (a, x) { return a + (x.c.scores[1] >= 4 ? x.r.share / 100 : 0); }, 0), 0, false), "kênh có điểm dễ rút từ 4"]])
        : el("p", { class: "note warn", text: "Tổng tỷ trọng đang là " + fmt.num(sum, 0) + "%. Chỉnh cho đủ 100% để xem kết quả chung." }),
        DT.plainTable({ head: ["Kênh", "100 triệu sau " + n + " năm", "Thực nhận mỗi năm", "Cần tăng giá mỗi năm để bằng tiết kiệm", "Mất khi giảm xấu (theo tỷ trọng)"], rows: P.map(function (x) {
          return [x.c.name, tr(100 * x.p.end), DT.delta(x.p.cagr, 1), fmt.pct(x.p.need, 1), tr(s.total * x.r.share / 100 * Math.min(100, x.r.drop) / 100)]; }) }),
        P.length <= 8 ? DT.lineFigure({ title: "100 triệu ở mỗi kênh theo giả định của bạn", sub: "Giá trị nếu bán vào cuối mỗi năm, đã trừ phí và thuế bạn nhập. Giả định tăng đều mỗi năm; thực tế lên xuống", height: 300, endLabels: true, refLine: 100,
          series: P.map(function (x, i) { return { name: x.c.name, color: all.indexOf(x.c) % 8 + 1, t: ts, v: x.p.path.map(function (v, j) { return j ? v * 100 : 100; }) }; }), yFmt: function (v) { return fmt.num(v, 0); }, tipFmt: function (v) { return fmt.num(v, 1) + " triệu"; },
          table: function () { return { head: ["Kênh"].concat(ts.map(function (_, i) { return "Năm " + i; })), rows: P.map(function (x) { return [x.c.name].concat(x.p.path.map(function (v, j) { return fmt.num(j ? v * 100 : 100, 1); })); }) }; } }) : null,
        el("div", { class: "row" }, [el("button", { type: "button", class: "btn primary", id: "mx-save", text: "Lưu thành tỷ trọng mục tiêu", disabled: !full, onclick: function () {
          var pf = DT.store.get("dautu.portfolio.v1", null) || { holdings: [] }, tg = {};
          s.rows.forEach(function (r) { if (r.share > 0) tg[by[r.key].cls] = (tg[by[r.key].cls] || 0) + r.share; });
          pf.targets = tg;
          msg.replaceChildren.apply(msg, DT.store.set("dautu.portfolio.v1", pf) ? ["Đã lưu. ", el("a", { href: "#danh-muc", text: "Mở danh mục" })] : ["Trình duyệt không cho lưu."]);
        } }), msg]),
        el("p", { class: "note", text: "Mức tăng giá mặc định là mức vừa đủ để bằng gửi tiết kiệm, không phải dự báo. Phí là số ví dụ. Hãy thay bằng số của bạn và đối chiếu với bảng tham chiếu bên dưới. Phép tính coi tiền thuê, lãi được đầu tư lại và chưa tính lạm phát, vốn vay." })]);
    }
    var msg = el("span", { class: "small muted", "aria-live": "polite" }), msg2 = el("span", { class: "small muted", id: "mx-note", "aria-live": "polite" });
    function table() {
      body.replaceChildren.apply(body, s.rows.map(function (r) {
        return el("tr", {}, [el("td", { class: "l" }, el("b", { text: by[r.key].name }))].concat(COLS.map(function (c) {
          var i = el("input", { type: "number", class: "inp", step: String(c[2]), value: String(r[c[0]]), "data-k": r.key + "-" + c[0], "aria-label": c[1] + ", " + by[r.key].name, inputmode: "decimal", style: { width: "5.6em" }, oninput: function () { var v = +i.value || 0; r[c[0]] = c[0] === "gain" ? Math.max(-90, Math.min(200, v)) : Math.max(0, Math.min(c[0] === "out" || c[0] === "in" ? 90 : 100, v)); draw(); } });
          return el("td", {}, i);
        })));
      }));
    }
    function pick() {
      return el("div", { class: "cr-pick", role: "group", "aria-label": "Chọn kênh để so" }, all.map(function (c) {
        var b = el("button", { type: "button", text: c.name, "aria-pressed": String(s.rows.some(function (r) { return r.key === c.key; })), onclick: function () {
          var i = s.rows.findIndex(function (r) { return r.key === c.key; });
          if (i >= 0) { if (s.rows.length > 1) s.rows.splice(i, 1); } else s.rows.push(fresh(c.key, 0));
          b.setAttribute("aria-pressed", String(s.rows.some(function (r) { return r.key === c.key; }))); table(); draw();
        } });
        return b;
      }));
    }
    var picks = el("div", {}, pick());
    table(); draw();
    return el("div", { class: "re-tool" }, [el("p", { text: "Chọn các kênh, đặt tỷ trọng rồi sửa từng ô theo cách bạn nghĩ. Kết quả tính lại ngay và được giữ trong trình duyệt này." }), picks,
      form(s, [{ id: "mx-total", label: "Tổng số tiền (triệu)", key: "total", step: "100" }, { id: "mx-years", label: "Số năm giữ", key: "years", step: "1" }, { id: "mx-base", label: "Lãi tiết kiệm để so (%/năm)", key: "base", step: "0.1" }], draw),
      el("div", { class: "boxed", tabindex: "0", role: "group", "aria-label": "Bảng giả định, cuộn ngang được" }, el("table", { class: "tbl", id: "mx-table" }, [el("thead", {}, el("tr", {}, [el("th", { class: "l", scope: "col", text: "Kênh" })].concat(COLS.map(function (c) { return el("th", { scope: "col", text: c[1] }); })))), body])),
      el("div", { class: "row", style: { "margin": "10px 0 16px" } }, [el("button", { type: "button", class: "btn", id: "mx-past", text: "Thử mức tăng hai năm qua", onclick: function () {
        var miss = []; s.rows.forEach(function (r) { var c = by[r.key]; if (c.past == null) { if (r.key !== "tiet-kiem") miss.push(c.name.toLowerCase()); } else r.gain = Math.round(c.past * 1000) / 10; }); table(); draw();
        msg2.textContent = "Đã điền mức tăng bình quân năm đo được trong quá khứ, không phải dự báo." + (miss.length ? " Giữ nguyên " + miss.join(", ") + " vì chưa có đủ số." : "");
      } }), el("button", { type: "button", class: "btn", id: "mx-even", text: "Mức bằng tiết kiệm", onclick: function () { s.rows.forEach(function (r) { r.gain = Math.round(DT.channelPath(rate(r), years(), s.base / 100).need * 1000) / 10; }); table(); draw(); msg2.textContent = "Mỗi kênh nhận mức tăng vừa đủ để bằng gửi tiết kiệm."; } }),
        el("button", { type: "button", class: "btn quiet", id: "mx-reset", text: "Đặt lại từ đầu", onclick: function () { keep("mix", {}); s.total = 1000; s.years = 5; s.base = C.base; s.rows = [["tiet-kiem", 40], ["quy-mo", 25], ["vang", 10], ["can-ho", 25]].filter(function (x) { return by[x[0]]; }).map(function (x) { return fresh(x[0], x[1]); });
        ["total", "years", "base"].forEach(function (k) { document.getElementById("mx-" + k).value = s[k]; }); DT.fill(picks, [pick()]); table(); draw(); msg2.textContent = ""; } }), msg2]), out]);
  }
  var SLOT = { fit: fit, mix: mix, rates: rates, deposit: deposit, securities: securities, ilp: ilp, breakeven: breakeven, leverage: leverage, crypto: crypto };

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
