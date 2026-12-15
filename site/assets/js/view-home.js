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

  function boardSection(board) {
    // Bản dựng có số liệu thật nhập tay: chỉ hiện con số thật, không ghép với chuỗi lịch sử mẫu.
    var sec = el("section", { class: "sec" }, el("h2", { text: "Thị trường cổ phiếu" }));
    var tiles = el("div", { class: "grid-auto" });
    board.indices.forEach(function (ix) {
      var rows = [
        el("div", { class: "lab", text: ix.name + " · " + fmt.date(board.asof) }),
        el("div", { class: "val", text: fmt.num(ix.last, 2) }),
        el("div", { class: "dl" }, [DT.delta(ix.chg_1d, 2), el("span", { class: "muted", text: "  ·  " + (ix.pts_1d >= 0 ? "+" : "−") + fmt.num(Math.abs(ix.pts_1d), 2) + " điểm" })])
      ];
      if (ix.ytd != null) rows.push(el("div", { class: "dl", style: { "margin-top": "6px" } }, [el("span", { class: "muted", text: "Từ đầu năm " }), DT.delta(ix.ytd, 1, { arrow: false })]));
      tiles.appendChild(el("div", { class: "tile", "data-index": ix.key }, rows));
    });
    sec.appendChild(tiles);
    sec.appendChild(el("p", { class: "note", style: { "margin-top": "12px" }, text: "Giá đóng cửa phiên " + fmt.date(board.asof) + ". Biểu đồ xu hướng, biên độ 52 tuần và độ rộng thị trường sẽ hiện khi trang chạy dữ liệu tự động hằng ngày." }));
    return sec;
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

  DT.views.home = function () {
    return DT.loadAll(["meta", "market", "channels"]).then(function (r) {
      var meta = r[0], market = r[1], ch = r[2];
      var root = el("section", { class: "view" });
      if (DT.isHidden("channels")) {
        root.appendChild(el("header", { class: "hero" }, [el("div", { class: "hero-text" }, [el("h1", { text: "Số liệu thật, không phỏng đoán" }),
          el("p", { class: "lede", text: "Chỉ số chứng khoán, vàng, đô la và lãi suất tiền gửi đã đối chiếu nguồn, cùng công cụ tính và kiến thức nền. Mỗi con số đều ghi ngày và nguồn." })]),
          DT.art.hero()]));
        root.appendChild(marketSection(market));
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Dùng ngay" }), el("div", { class: "alist" }, [
          ["#cong-cu", "Công cụ tính", "Lãi kép, phí và thuế một vòng mua bán, mục tiêu tích luỹ theo sức mua."],
          ["#danh-muc", "Danh mục của bạn", "Ghi khoản đầu tư, xem tỷ trọng và lãi lỗ; dữ liệu chỉ nằm trên máy bạn."],
          ["#kien-thuc", "Kiến thức đầu tư", "12 bài ngắn: lãi kép, CAGR, biến động, sụt giảm, Sharpe, P/E, quỹ mở, thuế và phí."]
        ].map(function (l) { return el("a", { href: l[0] }, [el("b", { text: l[1] }), el("span", { text: l[2] })]); }))]));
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
