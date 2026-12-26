// Trang Tổng quan: "100 triệu đồng gửi vào mỗi kênh" + thị trường hôm nay.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;

  function monthEndDay(ym) { return Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7), 0) / DT.DAY; }

  // Tính đường tăng trưởng của từng kênh từ tháng 12 năm (startYear − 1). Kênh chưa có số liệu ở mốc đó bị loại.
  DT.growthFrom = function (ch, startYear, amount, real) {
    var base = ch.months.indexOf((startYear - 1) + "-12");
    if (base < 0) base = ch.months.indexOf(startYear + "-01");
    if (base < 0) return { lines: [], skipped: ch.channels.map(function (c) { return c.name; }), months: [] };
    var months = ch.months.slice(base), t = months.map(monthEndDay), lastCpi = null, deflator = [];
    if (ch.last_day) t[t.length - 1] = Math.min(t[t.length - 1], Date.parse(ch.last_day) / DT.DAY);
    if (real) {
      var years = Object.keys(ch.cpi).map(Number).sort();
      var cum = 1;
      months.forEach(function (ym, i) {
        var y = +ym.slice(0, 4), m = +ym.slice(5, 7);
        if (i === 0) { deflator.push(1); return; }
        var rate = ch.cpi[y] != null ? ch.cpi[y] : (lastCpi != null ? lastCpi : ch.cpi[years[years.length - 1]]);
        if (ch.cpi[y] != null) lastCpi = ch.cpi[y];
        cum *= Math.pow(1 + rate, 1 / 12);
        deflator.push(cum);
        void m;
      });
    }
    var lines = [], skipped = [];
    ch.channels.forEach(function (c) {
      var lv = ch.levels[c.key].slice(base);
      if (lv[0] == null) { skipped.push(c.name); return; }
      var tt = [], vv = [];
      lv.forEach(function (x, i) { if (x != null) { tt.push(t[i]); vv.push(amount * x / lv[0] / (real ? deflator[i] : 1)); } });
      var yrs = (tt[tt.length - 1] - tt[0]) / 365.25, end = vv[vv.length - 1];
      lines.push({ key: c.key, name: c.name, color: c.slot, t: tt, v: vv, end: end, mult: end / amount,
        cagr: yrs >= 1 ? Math.pow(end / amount, 1 / yrs) - 1 : null });
    });
    return { lines: lines, skipped: skipped, months: months };
  };

  function growthModule(ch) {
    var years = ch.years.filter(function (y) { return ch.months.indexOf((y - 1) + "-12") >= 0 || ch.months.indexOf(y + "-01") >= 0; });
    var latest = years[years.length - 1];
    var hasCpi = Object.keys(ch.cpi || {}).length > 0;
    var hasBtc = ch.channels.some(function (c) { return c.key === "btc"; });
    var state = { year: Math.max(years[0], latest - 10), amount: 100, real: false, btc: false };
    var chartBox = el("div"), listBox = el("div", { class: "panel" }), noteBox = el("p", { class: "note" });

    function draw() {
      var amount = Math.max(1, state.amount) * 1e6, g = DT.growthFrom(ch, state.year, amount, state.real);
      if (!state.btc) g.lines = g.lines.filter(function (l) { return l.key !== "btc"; });   // biến động quá lớn, làm bẹt các kênh khác
      if (!g.lines.length) { chartBox.replaceChildren(DT.emptyState("Chưa có kênh nào đủ số liệu từ năm " + state.year + ".")); listBox.replaceChildren(); return; }
      chartBox.replaceChildren(DT.lineFigure({
        title: fmt.money(amount) + " bỏ vào mỗi kênh từ đầu năm " + state.year,
        sub: (state.real ? "Giá trị đã trừ lạm phát (sức mua của đồng tiền năm " + (state.year - 1) + ")" : "Giá trị danh nghĩa theo từng tháng") + ", chưa trừ thuế và phí giao dịch",
        series: g.lines, yFmt: fmt.money, refLine: amount, height: 360,
        table: function () {
          var idx = g.months.map(function (m, i) { return [m, i]; }).filter(function (p, i, a) { return p[0].slice(5) === "12" || i === a.length - 1; });
          return { head: ["Cuối kỳ"].concat(g.lines.map(function (l) { return l.name; })),
            rows: idx.map(function (p) {
              var day = monthEndDay(p[0]);
              var partial = p[1] === g.months.length - 1 && ch.last_day && ch.last_day.slice(5) !== "12-31";
              return [partial ? "Đến " + fmt.date(ch.last_day) : "Hết năm " + p[0].slice(0, 4)].concat(g.lines.map(function (l) {
                var v = DT.F.asOf(l.t, l.v, day + 1); return v == null ? "—" : fmt.money(v);
              }));
            }) };
        }
      }));
      var ranked = g.lines.slice().sort(function (a, b) { return b.end - a.end; }), max = ranked[0].end;
      var list = el("div", { class: "mlist" });
      ranked.forEach(function (l) {
        list.appendChild(el("div", { class: "nm" }, [el("span", { class: "key box", style: { "--k": DT.slot(l.color) } }), l.name]));
        list.appendChild(el("div", { class: "fg" }, [fmt.money(l.end), el("small", { text: fmt.mult(l.mult) + (l.cagr != null ? " · " + fmt.pct(l.cagr) + "/năm" : "") })]));
        list.appendChild(el("div", { class: "bar" }, el("i", { style: { width: Math.max(2, l.end / max * 100) + "%", "--k": DT.slot(l.color) } })));
      });
      var skipped = g.skipped.filter(function (n) { return state.btc || n !== "Bitcoin"; });
      DT.fill(listBox, [el("h2", { class: "h3", text: "Giá trị đến " + fmt.date(ch.last_day), style: { "margin-bottom": "12px" } }), list,
        skipped.length ? el("p", { class: "note", text: "Chưa có số liệu từ " + state.year + ": " + skipped.join(", ") + "." }) : null]);
      noteBox.textContent = "Kết quả quá khứ không báo trước tương lai. VN-Index là chỉ số giá nên chưa cộng cổ tức; nhóm quỹ chỉ gồm quỹ còn hoạt động; " +
        "tiền gửi tính theo lãi suất bình quân từng năm" + (state.real && hasCpi ? "; năm chưa có số liệu lạm phát tạm dùng mức của năm gần nhất." : ".");
    }

    var amountInput = el("input", { id: "g-amount", type: "number", min: "1", step: "10", value: String(state.amount), inputmode: "numeric",
      oninput: function () { state.amount = +amountInput.value || 100; draw(); } });
    var controls = el("div", { class: "controls" }, [
      DT.field("Bắt đầu từ năm", DT.select("g-year", years.map(function (y) { return [y, String(y)]; }), state.year, function (v) { state.year = +v; draw(); })),
      DT.field("Số tiền (triệu đồng)", amountInput),
      hasCpi ? el("label", { class: "check" }, [el("input", { id: "g-real", type: "checkbox", onchange: function (e) { state.real = e.target.checked; draw(); } }), "Trừ lạm phát"]) : null,
      hasBtc ? el("label", { class: "check" }, [el("input", { id: "g-btc", type: "checkbox", onchange: function (e) { state.btc = e.target.checked; draw(); } }), "Thêm Bitcoin"]) : null
    ]);
    draw();
    return el("div", {}, [controls, el("div", { class: "grid2" }, [chartBox, listBox]), el("div", { style: { "margin-top": "10px" } }, noteBox)]);
  }

  function isoDay(iso) { return Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / DT.DAY; }
  function bn(x) { return fmt.num(x, 0) + " tỷ"; }
  function signedBn(x) { return x == null ? "—" : (x > 0 ? "mua ròng " : x < 0 ? "bán ròng " : "") + fmt.num(Math.abs(x), 0) + " tỷ"; }

  // Độ rộng phiên: thanh ba đoạn tăng / đứng giá / giảm, có số và chữ để không phụ thuộc màu.
  function breadthBar(r) {
    var n = r.adv + r.dec + (r.unch || 0) || 1;
    function seg(v, cls, label) { return el("span", { class: "br-" + cls, style: { flex: v / n + " 1 0" }, title: label + ": " + v + " mã" }); }
    return el("div", {}, [
      el("div", { class: "breadth", role: "img", "aria-label": r.adv + " mã tăng, " + (r.unch || 0) + " mã đứng giá, " + r.dec + " mã giảm trên HOSE" },
        [seg(r.adv, "up", "Tăng"), seg(r.unch || 0, "ref", "Đứng giá"), seg(r.dec, "down", "Giảm")]),
      el("div", { class: "row small num", style: { "justify-content": "space-between", "margin-top": "6px" } }, [
        el("span", { class: "up", text: "▲ " + r.adv + " tăng" }), el("span", { class: "muted", text: (r.unch || 0) + " đứng giá" }),
        el("span", { class: "down", text: "▼ " + r.dec + " giảm" })])]);
  }

  function boardSection(board) {
    // Bản dựng có số liệu thật nhập tay: chỉ hiện con số thật, không ghép với chuỗi lịch sử mẫu.
    var sec = el("section", { class: "sec" }, el("h2", { text: "Thị trường cổ phiếu" }));
    var sess = board.sessions || [], COL = { VNINDEX: "vnindex", VN30: "vn30", HNX: "hnx", UPCOM: "upcom" };
    var tiles = el("div", { class: "grid-auto" });
    board.indices.forEach(function (ix) {
      var rows = [
        el("div", { class: "lab", text: ix.name + " · " + (ix.live ? DT.liveNote(board.live) : fmt.date(board.asof)) }),
        el("div", { class: "val", text: fmt.num(ix.last, 2) }),
        el("div", { class: "dl" }, [DT.delta(ix.chg_1d, 2), el("span", { class: "muted", text: "  ·  " + (ix.pts_1d >= 0 ? "+" : "−") + fmt.num(Math.abs(ix.pts_1d), 2) + " điểm" })])
      ];
      if (ix.ytd != null) rows.push(el("div", { class: "dl", style: { "margin-top": "6px" } }, [el("span", { class: "muted", text: "Từ đầu năm " }), DT.delta(ix.ytd, 1, { arrow: false })]));
      var pts = sess.filter(function (r) { return r[COL[ix.key]] != null; });
      if (pts.length > 2) {
        rows.push(DT.spark(pts.map(function (r) { return r[COL[ix.key]]; })));
        rows.push(el("div", { class: "small muted", text: pts.length + " phiên từ " + fmt.date(pts[0].date) }));
      }
      tiles.appendChild(el("div", { class: "tile", "data-index": ix.key }, rows));
    });
    sec.appendChild(tiles);
    // Mỗi ô lấy phiên gần nhất có đúng số đó (có phiên chỉ đối chiếu được một phần), và ghi ngày của chính số ấy.
    var lastOf = function (k) { return sess.filter(function (r) { return r[k] != null; }).slice(-1)[0]; };
    var lv = lastOf("value"), lf = lastOf("foreign"), lb = lastOf("adv"), today = [];
    if (board.live && board.live.vn.adv != null) {
      today.push(el("div", { class: "tile" }, [el("div", { class: "lab", text: "Độ rộng HOSE · " + DT.liveNote(board.live) }), breadthBar(board.live.vn)]));
      if (board.live.vn.value) today.push(el("div", { class: "tile" }, [el("div", { class: "lab", text: "Khớp lệnh HOSE · " + DT.liveNote(board.live) }), el("div", { class: "val num", text: bn(board.live.vn.value) })]));
    }
    if (lv) {
      var avg = sess.filter(function (r) { return r.value != null; }), avgV = avg.reduce(function (a, r) { return a + r.value; }, 0) / avg.length;
      today.push(el("div", { class: "tile" }, [el("div", { class: "lab", text: "Giá trị khớp lệnh HOSE · " + fmt.date(lv.date) }), el("div", { class: "val num", text: bn(lv.value) }),
        el("div", { class: "dl" }, [DT.delta(lv.value / avgV - 1, 0, { arrow: false }), el("span", { class: "muted", text: " so với bình quân " + avg.length + " phiên" })])]));
    }
    if (lf) today.push(el("div", { class: "tile" }, [el("div", { class: "lab", text: "Khối ngoại trên HOSE · " + fmt.date(lf.date) }),
      el("div", { class: "val num " + (lf.foreign > 0 ? "up" : lf.foreign < 0 ? "down" : ""), text: (lf.foreign > 0 ? "+" : lf.foreign < 0 ? "−" : "") + bn(Math.abs(lf.foreign)) }),
      el("div", { class: "dl muted", text: lf.foreign > 0 ? "Mua ròng" : lf.foreign < 0 ? "Bán ròng" : "Cân bằng" })]));
    if (lb) today.push(el("div", { class: "tile" }, [el("div", { class: "lab", text: "Độ rộng HOSE · " + fmt.date(lb.date) }), breadthBar(lb)]));
    if (today.length) sec.appendChild(el("div", { class: "grid-auto", id: "session-today", style: { "margin-top": "14px" } }, today));
    sec.appendChild(el("p", { class: "note", style: { "margin-top": "12px" }, text: (board.live ? "Chỉ số " + DT.liveNote(board.live).toLowerCase() + ", nguồn VNDirect, có thể trễ vài phút. Các ô còn lại là số chốt phiên " : "Giá đóng cửa phiên ") + fmt.date(board.asof) + "." }));
    return sec;
  }

  // Diễn biến các phiên gần đây: đường VN-Index, cột khối ngoại, bảng chi tiết. Toàn bộ là số thật nhập tay.
  function sessionsSection(board) {
    var sess = board.sessions || [];
    if (sess.length < 3) return null;
    var det = sess.filter(function (r) { return r.foreign != null; });     // phiên có số khối ngoại; cột khác thiếu thì ghi "—"
    var n2 = function (x) { return x == null ? "—" : fmt.num(x, 2); };
    var t = sess.map(function (r) { return isoDay(r.date); }), v = sess.map(function (r) { return r.vnindex; });
    var sec = el("section", { class: "sec", id: "sessions" }, [el("h2", { text: "Các phiên gần đây" }),
      el("p", { class: "lede", style: { "margin-bottom": "14px" }, text: "VN-Index " + sess.length + " phiên từ " + fmt.date(sess[0].date) + " đến " + fmt.date(sess[sess.length - 1].date) +
        ": " + (v[v.length - 1] >= v[0] ? "tăng " : "giảm ") + fmt.num(Math.abs(v[v.length - 1] - v[0]), 2) + " điểm (" + fmt.pct(v[v.length - 1] / v[0] - 1, 2) + ")." })]);
    var grid = el("div", { class: "grid2" });
    grid.appendChild(DT.lineFigure({ title: "VN-Index đóng cửa từng phiên", sub: "Điểm", height: 280, area: true,
      series: [{ name: "VN-Index", color: 1, t: t, v: v }], yFmt: function (x) { return fmt.num(x, 0); }, tipFmt: function (x) { return fmt.num(x, 2); },
      table: function () { return { head: ["Phiên", "VN-Index", "Thay đổi"], rows: sess.slice().reverse().map(function (r) {
        return [fmt.date(r.date), fmt.num(r.vnindex, 2), r.pts == null ? "—" : (r.pts >= 0 ? "+" : "−") + fmt.num(Math.abs(r.pts), 2)]; }) }; } }));
    if (det.length >= 2) grid.appendChild(DT.barFigure({ title: "Khối ngoại mua, bán ròng trên HOSE", sub: "Tỷ đồng; dương là mua ròng", height: 280, polarity: true,
      cats: det.map(function (r) { return r.date.slice(8, 10) + "/" + r.date.slice(5, 7); }), groups: [{ name: "Khối ngoại", values: det.map(function (r) { return r.foreign; }) }],
      yFmt: function (x) { return fmt.num(x, 0); },
      table: function () { return { head: ["Phiên", "Khối ngoại ròng"], rows: det.map(function (r) { return [fmt.date(r.date), signedBn(r.foreign)]; }) }; } }));
    sec.appendChild(grid);
    if (det.length) {
      var sumF = det.reduce(function (a, r) { return a + r.foreign; }, 0);
      sec.appendChild(el("div", { style: { "margin-top": "14px" } }, DT.plainTable({ head: ["Phiên", "VN-Index", "Thay đổi", "VN30", "HNX", "UPCoM", "GTGD HOSE", "Khối ngoại", "Tăng / giảm"],
        rows: det.slice().reverse().map(function (r) {
          return [fmt.date(r.date), fmt.num(r.vnindex, 2), r.chg == null ? "—" : DT.delta(r.chg, 2), n2(r.vn30), n2(r.hnx), n2(r.upcom),
            r.value == null ? "—" : bn(r.value), el("span", { class: r.foreign > 0 ? "up" : r.foreign < 0 ? "down" : "", text: signedBn(r.foreign) }), r.adv == null ? "—" : r.adv + " / " + r.dec];
        }) })));
      sec.appendChild(el("div", { class: "row", style: { "margin-top": "10px" } }, [el("button", { type: "button", class: "btn", id: "csv-sessions",
        onclick: function () { DT.proGate("Tải số liệu về máy (CSV)"); } }, ["Tải CSV ", el("span", { class: "tag", text: "Pro" })])]));
      sec.appendChild(el("p", { class: "note", style: { "margin-top": "8px" }, text: "Cộng " + det.length + " phiên, khối ngoại " + signedBn(sumF) +
        " trên HOSE. Giá trị khớp lệnh không gồm giao dịch thoả thuận. Đây là số liệu mô tả, không phải tín hiệu mua bán." }));
    }
    return sec;
  }

  // Vàng miếng trong nước so với giá thế giới quy đổi.
  function goldSection(board) {
    var g = board.spot && board.spot.gold, w = board.spot && board.spot.gold_world;
    if (!g || !w || !w.vnd_luong) return null;
    return el("section", { class: "sec", id: "gold" }, [el("h2", { text: "Vàng trong nước và thế giới" }),
      el("div", { class: "grid-auto" }, [
        DT.tile(g.name + " · bán ra", fmt.num(g.sell / 1e6, 1) + " triệu/lượng", el("span", { class: "muted", text: "Mua vào " + fmt.num(g.buy / 1e6, 1) + " triệu" })),
        DT.tile("Vàng thế giới · " + fmt.date(w.date), fmt.num(w.usd_oz, 0) + " USD/ounce", w.chg_1d ? DT.delta(w.chg_1d / (w.usd_oz - w.chg_1d), 1) : null),
        DT.tile("Thế giới quy đổi", fmt.num(w.vnd_luong / 1e6, 1) + " triệu/lượng", el("span", { class: "muted", text: "theo giá bán USD " + fmt.num(board.spot.usd.sell, 0) + " ₫" })),
        DT.tile("Trong nước cao hơn", fmt.num(w.premium / 1e6, 1) + " triệu/lượng", el("span", { class: "muted", text: fmt.pct(w.premium / w.vnd_luong, 1, false) + " so với giá quy đổi" }))]),
      el("p", { class: "note", style: { "margin-top": "10px" }, text: "Quy đổi: giá USD/ounce × 1,20565 ounce/lượng × giá bán USD, chưa gồm thuế, phí gia công và vận chuyển nên chênh lệch thực tế thấp hơn con số trên." })]);
  }

  function marketSection(market) {
    if (market.board && market.board.real) return boardSection(market.board);
    var sec = el("section", { class: "sec" }, el("h2", { text: "Thị trường cổ phiếu" }));
    if (!market.indices.length) { sec.appendChild(DT.emptyState("Chưa lấy được dữ liệu chỉ số trong lượt cập nhật gần nhất.")); return sec; }
    var tiles = el("div", { class: "grid-auto" });
    market.indices.forEach(function (ix) {
      var holder = el("div");
      tiles.appendChild(el("div", { class: "tile", "data-index": ix.key }, [
        el("div", { class: "lab", text: ix.name + " · " + fmt.date(ix.date) }),
        el("div", { class: "val", text: fmt.num(ix.last, 2) }),
        el("div", { class: "dl" }, [DT.delta(ix.chg_1d, 2), el("span", { class: "muted", text: "  ·  1 năm " }), DT.delta(ix.ret["1Y"], 1, { arrow: false })]),
        holder,
        el("div", { style: { "margin-top": "10px" } }, DT.range(ix.pos_52w, "Thấp 52 tuần " + fmt.num(ix.lo_52w, 0), "Cao " + fmt.num(ix.hi_52w, 0)))
      ]));
      DT.load("series_indices").then(function (s) {
        var j = DT.joinSeries(s[ix.key]); holder.replaceChildren(DT.spark(j.v.slice(-250)));
      }).catch(function () { /* thiếu chuỗi thì bỏ đường xu hướng */ });
    });
    sec.appendChild(tiles);
    var b = market.breadth || {};
    if (b.n) {
      var list = el("div", { class: "mlist", style: { "max-width": "520px", "margin-top": "18px" } });
      [["Mã tăng giá trong phiên", b.up, b.n], ["Mã giảm giá trong phiên", b.down, b.n], ["Mã đang trên đường trung bình 200 phiên", b.above_ma200, b.n_ma200 || b.n]].forEach(function (r) {
        list.appendChild(el("div", { class: "nm", text: r[0] }));
        list.appendChild(el("div", { class: "fg", text: r[1] + "/" + r[2] }));
        list.appendChild(el("div", { class: "bar" }, el("i", { style: { width: (r[2] ? r[1] / r[2] * 100 : 0) + "%" } })));
      });
      sec.appendChild(el("h3", { text: "Độ rộng trong " + b.n + " mã theo dõi", style: { "margin-top": "22px" } }));
      sec.appendChild(list);
    }
    return sec;
  }

  function landingHero() {
    var ctas = el("div", { class: "hero-cta" }, [
      el("a", { class: "btn primary lg", href: "#theo-doi", text: "Bắt đầu miễn phí" }),
      el("a", { class: "btn lg", href: "#bang-gia", text: "Xem gói Pro" })]);
    return el("header", { class: "hero landing" }, [el("div", { class: "hero-text" }, [
      el("h1", { text: "Số liệu đầu tư Việt Nam, rõ ràng trong một màn hình" }),
      el("p", { class: "lede", text: "Chỉ số chứng khoán, vàng, đô la, lãi suất và dòng tiền khối ngoại sau mỗi phiên, cùng công cụ theo dõi, cảnh báo và tính toán. Mỗi con số đều ghi ngày và nguồn." }),
      ctas,
      el("ul", { class: "trust" }, ["Không cần thẻ thanh toán", "Không quảng cáo", "Không theo dõi người xem"].map(function (t) {
        return el("li", {}, [el("span", { class: "yes", "aria-hidden": "true", text: "✓" }), t]);
      }))]), DT.art.hero()]);
  }

  var FEATURES = [
    ["#theo-doi", "Theo dõi và cảnh báo", "Ghim chỉ số, vàng, đô la; đặt ngưỡng để chuông báo khi số liệu chạm mức.", "<path d='M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z'/><path d='M10 20.5a2 2 0 0 0 4 0'/>"],
    ["#cong-cu", "Công cụ tính", "Lãi kép, phí và thuế một vòng mua bán, số tiền cần góp để đạt mục tiêu theo sức mua.", "<rect x='5' y='3.5' width='14' height='17' rx='2'/><path d='M8 7.5h8M8.5 12h1M11.5 12h1M14.5 12h1M8.5 15.5h1M11.5 15.5h1M14.5 15.5h1'/>"],
    ["#danh-muc", "Sổ danh mục", "Ghi các khoản đang giữ, xem tỷ trọng, lãi lỗ và độ lệch so với mục tiêu bạn tự đặt.", "<path d='M12 3.5v8.5h8.5A8.5 8.5 0 1 1 12 3.5z'/><path d='M15 3.8A8.5 8.5 0 0 1 20.2 9H15z'/>"],
    ["#kien-thuc", "Kiến thức có cách tính", "12 bài ngắn về lãi kép, CAGR, biến động, sụt giảm, Sharpe, P/E, quỹ mở, thuế và phí.", "<path d='M4 5.5c3-1 5.5-.6 8 1 2.5-1.6 5-2 8-1v13c-3-1-5.5-.6-8 1-2.5-1.6-5-2-8-1z'/><path d='M12 6.5v13'/>"],
    ["#phuong-phap", "Số liệu có kiểm chứng", "Mỗi lần cập nhật được kiểm tra chéo tự động; lệch là không xuất bản.", "<path d='M12 3.5l7 3v5.5c0 4.2-3 7.5-7 8.5-4-1-7-4.3-7-8.5V6.5z'/><path d='M8.5 12l2.5 2.5 4.5-5'/>"],
    ["#tim", "Tìm nhanh mọi thứ", "Nhấn Ctrl+K để mở chỉ số, công cụ, bài viết hay câu hỏi chỉ bằng vài chữ.", "<circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/>"]
  ];
  function featureSection() {
    return el("section", { class: "sec", id: "features" }, [el("h2", { text: "Mọi thứ để tự quyết định có căn cứ" }),
      el("div", { class: "feature-grid" }, FEATURES.map(function (f) {
        var ic = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        ic.setAttribute("viewBox", "0 0 24 24"); ic.setAttribute("aria-hidden", "true"); ic.setAttribute("class", "f-ic");
        ic.innerHTML = f[3];                                         // biểu tượng tĩnh do trang tự vẽ
        var a = el("a", { class: "feature", href: f[0] === "#tim" ? "#tong-quan" : f[0] }, [ic, el("h3", { text: f[1] }), el("p", { text: f[2] })]);
        if (f[0] === "#tim") a.addEventListener("click", function (e) { e.preventDefault(); if (DT.openSearch) DT.openSearch(); });
        return a;
      }))]);
  }
  function plansTeaser(c) {
    var plans = (c.plans || []).filter(function (p) { return p.key !== "team"; });
    return el("section", { class: "sec", id: "plans" }, [el("h2", { text: "Miễn phí cho nhu cầu cơ bản, Pro khi cần nhiều hơn" }),
      el("div", { class: "plan-mini-grid" }, plans.map(function (p) {
        var price = p.price_month ? fmt.num(p.price_month, 0) + " ₫/tháng" : "0 ₫";
        return el("a", { class: "plan-mini" + (p.featured ? " featured" : ""), href: "#bang-gia" }, [
          el("div", { class: "row", style: { "justify-content": "space-between" } }, [el("h3", { text: p.name }), p.key === "pro" ? el("span", { class: "tag", text: "Danh sách chờ" }) : null]),
          el("div", { class: "price" }, [el("b", { text: price }), p.key === "pro" ? el("span", { class: "small muted", text: " giá dự kiến" }) : null]),
          el("p", { class: "muted", text: p.blurb })]);
      })), el("p", {}, el("a", { href: "#bang-gia", text: "So sánh chi tiết các gói" }))]);
  }
  function faqTeaser(c) {
    var items = (c.faq || []).slice(0, 3);
    return el("section", { class: "sec" }, [el("h2", { text: "Câu hỏi thường gặp" }), el("div", { class: "faq" }, items.map(function (f) {
      return el("details", {}, [el("summary", { text: f.q }), el("p", { text: f.a })]);
    })), el("p", {}, el("a", { href: "#hoi-dap", text: "Xem tất cả câu hỏi" }))]);
  }

  DT.views.home = function () {
    return DT.loadAll(["meta", "market", "channels"]).then(function (r) {
      var meta = r[0], market = r[1], ch = r[2];
      var root = el("section", { class: "view" });
      if (DT.isHidden("channels")) {
        root.appendChild(landingHero());
        var ms = marketSection(DT.market || market);
        root.appendChild(ms);
        DT.liveListeners.push(function () { var x = marketSection(DT.market || market); ms.replaceWith(x); ms = x; });
        var gc = DT.groupsCard(); if (gc) root.appendChild(gc);
        var wk = DT.weeklyCard(); if (wk) root.appendChild(wk);
        var cc = DT.cryptoCard(); if (cc) root.appendChild(cc);
        var rc = DT.realtyCard(); if (rc) root.appendChild(rc);
        if (market.board) [sessionsSection(market.board), goldSection(market.board)].forEach(function (x) { if (x) root.appendChild(x); });
        root.appendChild(featureSection());
        var tail = el("div");
        root.appendChild(tail);
        DT.load("commerce").then(function (c) { DT.fill(tail, [plansTeaser(c), DT.newsletterBand("home-news"), faqTeaser(c)]); }).catch(function () {});
        return root;
      }
      root.appendChild(el("header", { class: "hero" }, [el("div", { class: "hero-text" }, [
        el("h1", { text: "100 triệu đồng gửi vào mỗi kênh, nay thành bao nhiêu?" }),
        el("p", { class: "lede", text: "Cổ phiếu, quỹ mở, tiết kiệm, vàng, đô la: đặt cạnh nhau trên cùng một mốc thời gian và cùng một cách tính. Chọn năm bắt đầu để thấy mỗi kênh đã đi qua những gì." })]),
        DT.art.hero()]));
      if (meta.snapshot && ch.channels.length) root.appendChild(el("p", { class: "note demo-note", text: "Biểu đồ so sánh dưới đây đang dùng dữ liệu mẫu, chưa phải số liệu thị trường." }));
      root.appendChild(ch.channels.length ? growthModule(ch) : DT.emptyState("Chưa có dữ liệu so sánh kênh trong lượt cập nhật gần nhất."));
      root.appendChild(marketSection(market));
      var links = el("section", { class: "sec" }, [el("h2", { text: "Xem tiếp" }), el("div", { class: "alist" }, [
        ["#kenh-dau-tu", "So sánh kênh đầu tư", "Lợi nhuận từng năm, mức sụt giảm sâu nhất và độ tương quan giữa các kênh."],
        ["#quy-mo", "Bảng quỹ mở", meta.counts.funds + " quỹ: lợi nhuận, biến động, phí, danh mục nắm giữ."],
        ["#co-phieu", "Bộ lọc cổ phiếu", meta.counts.stocks + " mã: giá, chỉ số cơ bản, thanh khoản, vị trí trong nhóm."],
        ["#cong-cu", "Công cụ tính", "Lãi kép, mua định kỳ trên số liệu quá khứ, phí và thuế giao dịch."]
      ].map(function (l) { return el("a", { href: l[0] }, [el("b", { text: l[1] }), el("span", { text: l[2] })]); }))]);
      root.appendChild(links);
      return root;
    });
  };
})();
