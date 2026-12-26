// Trang Cổ phiếu: danh mục theo dõi (bộ lọc, bản đồ nhiệt, theo ngành, so sánh) + trang chi tiết từng mã.
// Mọi con số là thống kê mô tả trên dữ liệu quá khứ; trang không đưa ra nhận định về triển vọng của mã nào.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, A = DT.acct;
  var PCT = [["value", "Định giá", "P/E, P/B thấp và cổ tức cao so với nhóm"], ["quality", "Hiệu quả", "ROE, ROA cao so với nhóm"],
    ["momentum", "Đà giá", "Lợi nhuận 12 tháng (bỏ tháng gần nhất) cao so với nhóm"], ["stability", "Ổn định", "Biến động giá 1 năm thấp so với nhóm"]];
  var TABS = [["", "Bộ lọc"], ["ban-do", "Bản đồ nhiệt"], ["nganh", "Theo ngành"], ["so-sanh", "So sánh"]];
  var ratio = function (x) { return x == null ? "—" : fmt.num(x, 1); };
  var share = function (x) { return fmt.pct(x, 1, false); };
  var bn = function (x, d) { return x == null ? "—" : (x > 0 ? "+" : x < 0 ? "−" : "") + fmt.num(Math.abs(x), d == null ? 1 : d); };
  function signed(x, d) { return el("span", { class: "num " + (x > 0 ? "up" : x < 0 ? "down" : "muted"), text: bn(x, d) }); }
  var watched = function (r) { return A.watch.some(function (w) { return w.key === A.stockKey(r.symbol); }); };

  // Chuỗi giá một mã: bản dữ liệu thật mỗi mã một tệp (chỉ tải khi mở), bản mẫu gộp chung một tệp.
  function loadSeries(data, sym) {
    return data.files ? DT.load("ma/" + sym) : DT.load("series_stocks").then(function (all) { return DT.joinSeries(all[sym]); });
  }
  function sma(v, n) {
    var out = [], sum = 0;
    for (var i = 0; i < v.length; i++) { sum += v[i]; if (i >= n) sum -= v[i - n]; out.push(i >= n - 1 ? sum / n : null); }
    return out;
  }
  function from(s, t0) {                                // cắt {t, v} từ ngày t0
    var i = 0; while (i < s.t.length && s.t[i] < t0) i++;
    return { t: s.t.slice(i), v: s.v.slice(i) };
  }
  function sourceNote(data) {
    return "Giá đã điều chỉnh: " + (data.source || "chưa rõ nguồn") + ". Chỉ số cơ bản: " + (data.ratios_source || "chưa có") + (data.ratios_date ? ", cập nhật " + fmt.date(data.ratios_date) : "") +
      (data.foreign_source ? ". Khối ngoại: " + data.foreign_source : "") + ".";
  }

  // ---------------------------------------------------------------- bộ lọc
  function screener(data) {
    var box = el("div"), hasVn30 = data.rows.some(function (r) { return r.vn30; }), hasFr = data.rows.some(function (r) { return r.fr_1d != null; });
    var st = { set: "ALL", sector: "ALL", ex: "ALL", q: "", pe: null, roe: null, adv: null, ma: false };
    var sectors = Array.from(new Set(data.rows.map(function (r) { return r.sector; }))).sort(function (a, b) { return a.localeCompare(b, "vi"); });
    var exs = Array.from(new Set(data.rows.map(function (r) { return r.exchange; }).filter(Boolean)));
    function filtered() {
      var q = st.q.trim().toLowerCase();
      return data.rows.filter(function (r) {
        return (st.set === "ALL" || (st.set === "VN30" ? r.vn30 : watched(r))) &&
          (st.sector === "ALL" || r.sector === st.sector) && (st.ex === "ALL" || r.exchange === st.ex) &&
          (!q || (r.symbol + " " + r.name).toLowerCase().indexOf(q) >= 0) &&
          (st.pe == null || (r.pe != null && r.pe > 0 && r.pe <= st.pe)) &&
          (st.roe == null || (r.roe != null && r.roe * 100 >= st.roe)) &&
          (st.adv == null || (r.adv_20 != null && r.adv_20 >= st.adv)) &&
          (!st.ma || (r.ma200 != null && r.price > r.ma200));
      });
    }
    var cols = [
      { key: "sym", label: "Mã", align: "l", val: function (r) { return r.symbol; }, cell: function (r) {
        return el("span", { class: "symcell" }, [DT.watchToggle(r.symbol), el("span", {}, [el("a", { class: "sym", href: "#co-phieu-" + r.symbol, text: r.symbol }), r.stale ? el("span", { class: "tag", text: "Giá " + fmt.date(r.date) }) : null, el("span", { class: "sub2", text: r.name })])]); } },
      { key: "sec", label: "Ngành", align: "l", val: function (r) { return r.sector; } },
      { key: "px", label: "Giá (₫)", val: function (r) { return r.price; }, cell: function (r) { return fmt.num(r.price); } },
      { key: "d1", label: "1 ngày", val: function (r) { return r.chg_1d; }, cell: function (r) { return r.limit ? el("span", {}, [DT.delta(r.chg_1d, 1, { arrow: false }), el("span", { class: "tag", text: r.limit > 0 ? "Trần" : "Sàn" })]) : DT.delta(r.chg_1d, 1, { arrow: false }); } },
      { key: "m1", label: "1 tháng", val: function (r) { return r.ret["1M"]; }, cell: function (r) { return DT.delta(r.ret["1M"], 1, { arrow: false }); } },
      { key: "y1", label: "1 năm", val: function (r) { return r.ret["1Y"]; }, cell: function (r) { return DT.delta(r.ret["1Y"], 1, { arrow: false }); } },
      { key: "pe", label: "P/E", firstDir: "asc", title: "Giá trên lợi nhuận mỗi cổ phiếu", val: function (r) { return r.pe; }, cell: function (r) { return ratio(r.pe); } },
      { key: "pb", label: "P/B", firstDir: "asc", title: "Giá trên giá trị sổ sách mỗi cổ phiếu", val: function (r) { return r.pb; }, cell: function (r) { return ratio(r.pb); } },
      { key: "roe", label: "ROE", title: "Lợi nhuận trên vốn chủ sở hữu", val: function (r) { return r.roe; }, cell: function (r) { return share(r.roe); } },
      { key: "dy", label: "Cổ tức", title: "Cổ tức tiền mặt 12 tháng trên giá", val: function (r) { return r.div_yield; }, cell: function (r) { return share(r.div_yield); } }
    ].concat(hasFr ? [
      { key: "fr1", label: "Khối ngoại phiên (tỷ)", title: "Giá trị ròng của khối ngoại trong phiên; dương là mua ròng", val: function (r) { return r.fr_1d; }, cell: function (r) { return signed(r.fr_1d); } },
      { key: "fr20", label: "Khối ngoại 20 phiên (tỷ)", title: "Tổng giá trị ròng của khối ngoại 20 phiên", val: function (r) { return r.fr_20d; }, cell: function (r) { return signed(r.fr_20d, 0); } }
    ] : []).concat([
      { key: "vol", label: "Biến động", firstDir: "asc", title: "Độ lệch chuẩn lợi nhuận 1 năm, quy năm", val: function (r) { return r.vol_1y; }, cell: function (r) { return share(r.vol_1y); } },
      { key: "adv", label: "GTGD 20 phiên (tỷ)", title: "Giá trị giao dịch bình quân mỗi phiên", val: function (r) { return r.adv_20; }, cell: function (r) { return fmt.num(r.adv_20, 1); } },
      { key: "pos", label: "Trong biên độ 52 tuần", val: function (r) { return r.pos_52w; }, cell: function (r) { return DT.pbar(r.pos_52w == null ? null : r.pos_52w * 100); } }
    ]).concat(PCT.map(function (p) {
      return { key: p[0], label: p[1], title: p[2], val: function (r) { return r.pct[p[0]]; }, cell: function (r) { return DT.pbar(r.pct[p[0]]); } };
    }));
    var table = DT.table({ rows: filtered(), sortKey: "adv", cols: cols });
    var count = el("p", { class: "small muted", "aria-live": "polite" });
    function update() {
      var rows = filtered(); table.update(rows);
      count.textContent = rows.length + "/" + data.rows.length + " mã khớp bộ lọc" + (st.set === "MINE" && !rows.length ? ". Bấm ☆ cạnh mã để đưa vào danh sách của bạn." : "");
    }
    function numField(label, id, key, ph) {
      var inp = el("input", { id: id, type: "number", step: "any", placeholder: ph, inputmode: "decimal", oninput: function () { st[key] = inp.value === "" ? null : +inp.value; update(); } });
      return DT.field(label, inp);
    }
    var search = el("input", { id: "st-q", type: "search", placeholder: "Mã hoặc tên công ty", oninput: function () { st.q = search.value; update(); } });
    box.appendChild(DT.chips([["ALL", "Tất cả"]].concat(hasVn30 ? [["VN30", "Rổ VN30"]] : [], [["MINE", "Tôi theo dõi"]]), "ALL", function (v) { st.set = v; update(); }, "Nhóm mã"));
    box.appendChild(el("div", { class: "controls", style: { "margin-top": "12px" } }, [
      DT.field("Ngành", DT.select("st-sector", [["ALL", "Tất cả ngành"]].concat(sectors.map(function (s) { return [s, s]; })), "ALL", function (v) { st.sector = v; update(); })),
      exs.length > 1 ? DT.field("Sàn", DT.select("st-ex", [["ALL", "Tất cả"]].concat(exs.map(function (e) { return [e, e]; })), "ALL", function (v) { st.ex = v; update(); })) : null,
      DT.field("Tìm mã", search),
      numField("P/E tối đa", "st-pe", "pe", "ví dụ 15"), numField("ROE tối thiểu (%)", "st-roe", "roe", "ví dụ 15"),
      numField("GTGD tối thiểu (tỷ/phiên)", "st-adv", "adv", "ví dụ 20"),
      el("label", { class: "check" }, [el("input", { id: "st-ma", type: "checkbox", onchange: function (e) { st.ma = e.target.checked; update(); } }), "Giá trên trung bình 200 phiên"])
    ]));
    box.appendChild(count); box.appendChild(table); update();
    DT.liveListeners.push(update);
    return box;
  }

  // ---------------------------------------------------------------- theo ngành
  function bySector(rows) {
    var g = {};
    rows.forEach(function (r) { (g[r.sector] = g[r.sector] || []).push(r); });
    function sum(xs, f) { var s = 0, n = 0; xs.forEach(function (r) { var v = f(r); if (v != null) { s += v; n++; } }); return n ? s : null; }
    function median(xs, f) { var v = xs.map(f).filter(function (x) { return x != null; }).sort(function (a, b) { return a - b; }), m = v.length >> 1; return v.length < 3 ? null : v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; }
    // Biến động ngành: bình quân gia quyền theo vốn hoá đầu kỳ, chỉ trên các mã có đủ số liệu.
    function weighted(xs, f) {
      var w = 0, s = 0;
      xs.forEach(function (r) { var c = f(r); if (c != null && r.mcap) { var w0 = r.mcap / (1 + c); w += w0; s += w0 * c; } });
      return w ? s / w : null;
    }
    return Object.keys(g).map(function (k) {
      var xs = g[k], act = xs.filter(function (r) { return !r.stale; });
      return { name: k, rows: xs, n: xs.length, mcap: sum(xs, function (r) { return r.mcap; }),
        d1: weighted(act, function (r) { return r.chg_1d; }), m1: weighted(xs, function (r) { return r.ret["1M"]; }), y1: weighted(xs, function (r) { return r.ret["1Y"]; }),
        up: act.filter(function (r) { return r.chg_1d > 0; }).length, down: act.filter(function (r) { return r.chg_1d < 0; }).length,
        pe: median(xs, function (r) { return r.pe; }), pb: median(xs, function (r) { return r.pb; }), roe: median(xs, function (r) { return r.roe; }),
        adv: sum(xs, function (r) { return r.adv_20; }), fr: sum(xs, function (r) { return r.fr_20d; }) };
    });
  }
  function sectors(data) {
    var gs = bySector(data.rows), box = el("div"), t = DT.table({ rows: gs, sortKey: "mcap", cols: [
      { key: "name", label: "Ngành", align: "l", val: function (g) { return g.name; }, cell: function (g) {
        return el("span", {}, [el("b", { text: g.name }), el("span", { class: "sub2", text: g.rows.slice().sort(function (a, b) { return (b.mcap || 0) - (a.mcap || 0); }).slice(0, 6).map(function (r) { return r.symbol; }).join(", ") + (g.n > 6 ? "…" : "") })]); } },
      { key: "n", label: "Số mã", val: function (g) { return g.n; } },
      { key: "mcap", label: "Vốn hoá (nghìn tỷ)", val: function (g) { return g.mcap; }, cell: function (g) { return g.mcap == null ? "—" : fmt.num(g.mcap / 1000, 0); } },
      { key: "d1", label: "1 ngày", title: "Bình quân gia quyền theo vốn hoá", val: function (g) { return g.d1; }, cell: function (g) { return DT.delta(g.d1, 1, { arrow: false }); } },
      { key: "ud", label: "Tăng / giảm", val: function (g) { return g.up - g.down; }, cell: function (g) { return g.up + " / " + g.down; } },
      { key: "m1", label: "1 tháng", val: function (g) { return g.m1; }, cell: function (g) { return DT.delta(g.m1, 1, { arrow: false }); } },
      { key: "y1", label: "1 năm", val: function (g) { return g.y1; }, cell: function (g) { return DT.delta(g.y1, 1, { arrow: false }); } },
      { key: "pe", label: "P/E trung vị", firstDir: "asc", val: function (g) { return g.pe; }, cell: function (g) { return ratio(g.pe); } },
      { key: "pb", label: "P/B trung vị", firstDir: "asc", val: function (g) { return g.pb; }, cell: function (g) { return ratio(g.pb); } },
      { key: "roe", label: "ROE trung vị", val: function (g) { return g.roe; }, cell: function (g) { return share(g.roe); } },
      { key: "adv", label: "GTGD 20 phiên (tỷ)", val: function (g) { return g.adv; }, cell: function (g) { return fmt.num(g.adv, 0); } },
      { key: "fr", label: "Khối ngoại 20 phiên (tỷ)", val: function (g) { return g.fr; }, cell: function (g) { return signed(g.fr, 0); } }] });
    box.appendChild(t); t.update(gs);
    box.appendChild(el("p", { class: "note", text: "Chỉ tính các mã trong danh mục, không phải toàn ngành. Biến động ngành là bình quân gia quyền theo vốn hoá; P/E, P/B, ROE là trung vị, cần từ 3 mã có số liệu." }));
    return box;
  }

  // ---------------------------------------------------------------- bản đồ nhiệt
  function heatmap(data) {
    var box = el("div"), holder = el("div"), st = { by: "chg_1d", size: "mcap" };
    var BY = { chg_1d: ["1 ngày", 0.05, function (r) { return r.stale ? null : r.chg_1d; }], m1: ["1 tháng", 0.15, function (r) { return r.ret["1M"]; }], y1: ["1 năm", 0.5, function (r) { return r.ret["1Y"]; }] };
    var SIZE = { mcap: ["Vốn hoá", function (r) { return r.mcap; }, "vốn hoá"], adv: ["GTGD 20 phiên", function (r) { return r.adv_20; }, "giá trị giao dịch"] };
    function draw() {
      var by = BY[st.by], sz = SIZE[st.size], rows = data.rows.filter(function (r) { return sz[1](r) > 0; });
      var groups = bySector(rows).map(function (g) {
        return { name: g.name, items: g.rows.map(function (r) { return { name: r.symbol, full: r.name, size: sz[1](r), chg: by[2](r), href: "#co-phieu-" + r.symbol }; }) };
      });
      holder.replaceChildren(DT.treemapFigure({ title: "Biến động " + by[0] + " theo ngành", sub: "Ô lớn theo " + sz[2] + "; xanh dương là tăng, đỏ là giảm, đậm nhất từ ±" + fmt.num(by[1] * 100, 0) + "%. Bấm vào ô để xem chi tiết mã.",
        height: window.innerWidth < 640 ? 620 : 560, groups: groups, max: by[1], sizeName: sz[0], sizeFmt: function (v) { return fmt.num(v, 0) + " tỷ"; }, chgName: by[0], chgFmt: function (v) { return fmt.pct(v, 1); },
        table: function () { return { head: ["Mã", "Ngành", by[0], sz[0] + " (tỷ)"], rows: rows.slice().sort(function (a, b) { return sz[1](b) - sz[1](a); }).map(function (r) { return [r.symbol, r.sector, fmt.pct(by[2](r), 1), fmt.num(sz[1](r), 0)]; }) }; } }));
    }
    box.appendChild(el("div", { class: "controls" }, [
      DT.chips(Object.keys(BY).map(function (k) { return [k, BY[k][0]]; }), st.by, function (v) { st.by = v; draw(); }, "Kỳ biến động"),
      DT.chips(Object.keys(SIZE).map(function (k) { return [k, "Ô theo " + SIZE[k][2]]; }), st.size, function (v) { st.size = v; draw(); }, "Cỡ ô")]));
    box.appendChild(holder); draw();
    DT.liveListeners.push(function () { if (st.by === "chg_1d") draw(); });
    return box;
  }

  // ---------------------------------------------------------------- so sánh
  function compare(data) {
    var box = el("div"), out = el("div"), max = A.limits().compare || 4, st = { range: "1" }, my = 0;
    var bySym = {}; data.rows.forEach(function (r) { bySym[r.symbol] = r; });
    var mine = data.rows.filter(watched).map(function (r) { return r.symbol; });
    var byCap = data.rows.slice().sort(function (a, b) { return (b.mcap || 0) - (a.mcap || 0); }).map(function (r) { return r.symbol; });
    var pick = (mine.length >= 2 ? mine : byCap).slice(0, Math.min(3, max));
    var chosen = el("div", { class: "row" });
    var add = DT.select("cmp-add", [["", "Chọn mã để thêm"]].concat(data.rows.map(function (r) { return [r.symbol, r.symbol + " · " + r.name]; })), "", function (v) {
      add.value = "";
      if (!v || pick.indexOf(v) >= 0) return;
      if (pick.length >= max) { DT.proGate("So sánh hơn " + max + " mã cùng lúc"); return; }
      pick.push(v); draw();
    });
    function draw() {
      var id = ++my;
      chosen.replaceChildren.apply(chosen, pick.map(function (s, i) {
        return el("span", { class: "al-chip" }, [el("span", { class: "key", style: { "--k": DT.slot(i + 1), display: "inline-block", width: "12px", "border-top": "3px solid " + DT.slot(i + 1) } }), " " + s, pick.length > 1 ? el("button", { type: "button", class: "chip-x", "aria-label": "Bỏ " + s, html: "&times;", onclick: function () { pick.splice(pick.indexOf(s), 1); draw(); } }) : null]);
      }));
      Promise.all(pick.map(function (s) { return loadSeries(data, s); })).then(function (ss) {
        if (id !== my) return;
        var end = Math.max.apply(null, ss.map(function (s) { return s.t[s.t.length - 1]; })), t0 = end - Math.round(+st.range * 365.25);
        t0 = Math.max.apply(null, [t0].concat(ss.map(function (s) { return s.t[0]; })));         // cùng một ngày gốc cho mọi mã
        var series = ss.map(function (s, i) { var c = from(s, t0), b = c.v[0]; return { name: pick[i], color: i + 1, t: c.t, v: c.v.map(function (v) { return (v / b - 1) * 100; }) }; });
        var f = function (v) { return bn(v, 0) + "%"; };
        var METRICS = [["Giá (₫)", function (r) { return fmt.num(r.price); }], ["1 tháng", function (r) { return fmt.pct(r.ret["1M"], 1); }], ["1 năm", function (r) { return fmt.pct(r.ret["1Y"], 1); }],
          ["Vốn hoá (tỷ)", function (r) { return fmt.num(r.mcap, 0); }], ["P/E", function (r) { return ratio(r.pe); }], ["P/B", function (r) { return ratio(r.pb); }], ["ROE", function (r) { return share(r.roe); }],
          ["Cổ tức", function (r) { return share(r.div_yield); }], ["Biến động 1 năm", function (r) { return share(r.vol_1y); }], ["Sụt giảm sâu nhất (tối đa 5 năm)", function (r) { return fmt.pct(r.mdd, 1); }],
          ["Beta 1 năm", function (r) { return r.beta_1y == null ? "—" : fmt.num(r.beta_1y, 2); }], ["GTGD 20 phiên (tỷ)", function (r) { return fmt.num(r.adv_20, 1); }]];
        out.replaceChildren(
          DT.lineFigure({ title: "Thay đổi giá từ " + fmt.day(t0), sub: "Phần trăm so với ngày gốc chung; giá đã điều chỉnh cổ tức và chia tách", series: series, yFmt: f, tipFmt: function (v) { return bn(v, 1) + "%"; }, refLine: 0, endLabels: true,
            table: function () { return DT.monthlyTable(series, function (v) { return bn(v, 1) + "%"; }); } }),
          el("div", { class: "tablewrap", tabindex: "0", role: "group", "aria-label": "Bảng so sánh, cuộn được", style: { "margin-top": "14px" } }, el("table", { class: "tbl" }, [
            el("thead", {}, el("tr", {}, [el("th", { class: "l", scope: "col", text: "Chỉ tiêu" })].concat(pick.map(function (s) { return el("th", { scope: "col" }, el("a", { href: "#co-phieu-" + s, text: s })); })))),
            el("tbody", {}, METRICS.map(function (m) { return el("tr", {}, [el("th", { class: "l", scope: "row", text: m[0] })].concat(pick.map(function (s) { return el("td", { class: "num", text: m[1](bySym[s]) }); }))); }))])));
      }).catch(function () { if (id === my) out.replaceChildren(DT.emptyState("Chưa tải được chuỗi giá. Thử tải lại trang.")); });
    }
    box.appendChild(el("div", { class: "controls" }, [DT.field("Thêm mã", add), DT.chips([["0.5", "6 tháng"], ["1", "1 năm"], ["3", "3 năm"], ["5", "5 năm"]], st.range, function (v) { st.range = v; draw(); }, "Khoảng thời gian")]));
    box.appendChild(chosen); box.appendChild(out); draw();
    return box;
  }

  DT.views.stocks = function (tab) {
    return Promise.all([DT.load("stocks"), A.ready]).then(function (r) {
      var data = r[0], root = el("section", { class: "view" }), cur = tab || "";
      var title = { "": "Bộ lọc cổ phiếu", "ban-do": "Bản đồ nhiệt cổ phiếu", nganh: "Cổ phiếu theo ngành", "so-sanh": "So sánh cổ phiếu" }[cur];
      root.appendChild(el("header", {}, [
        el("h1", { text: title }),
        el("p", { class: "lede", text: data.rows.length ? data.rows.length + " mã trong danh mục theo dõi, giá đóng cửa đến " + fmt.date(data.asof) + "." +
          (cur ? "" : " Mỗi cột là một phép đo trên số liệu quá khứ. Bốn cột cuối cho biết mã đứng ở đâu trong nhóm (0 thấp nhất, 100 cao nhất) theo từng tiêu chí.") : "" })
      ]));
      var liveP = el("p", { class: "live-note" });
      function liveText() { liveP.hidden = !data.live; if (data.live) liveP.textContent = DT.liveNote(data.live) + ": giá và mức thay đổi 1 ngày lấy từ VNDirect, có thể trễ vài phút. Các cột khác theo giá đóng cửa " + fmt.date(data.asof) + "."; }
      liveText(); DT.liveListeners.push(liveText); root.appendChild(liveP);
      if (!data.rows.length) { root.appendChild(DT.emptyState("Chưa lấy được dữ liệu cổ phiếu trong lượt cập nhật gần nhất.")); return root; }
      root.appendChild(el("nav", { class: "chips subtabs", "aria-label": "Cách xem cổ phiếu" }, TABS.map(function (t) {
        return el("a", { class: "chip", href: "#co-phieu" + (t[0] ? "-" + t[0] : ""), text: t[1], "aria-current": t[0] === cur ? "page" : null });
      })));
      (data.notices || []).forEach(function (n) { root.appendChild(el("p", { class: "hit-banner", role: "note", text: n })); });
      root.appendChild({ "": screener, "ban-do": heatmap, nganh: sectors, "so-sanh": compare }[cur](data));
      root.appendChild(el("p", { class: "note", style: { "margin-top": "14px" }, text: sourceNote(data) +
        " Trang này là công cụ tra cứu và sàng lọc; nó không cho biết mã nào phù hợp với bạn." }));
      if (data.reviewed) root.appendChild(el("p", { class: "note", text: "Danh mục gồm 30 mã của rổ VN30 (hiệu lực từ " + fmt.date(data.vn30_effective) + ") và các mã có thanh khoản hoặc vốn hoá lớn trên HOSE, HNX, UPCoM; lập ngày " + fmt.date(data.reviewed) + ". Việc một mã có mặt trong danh mục không phải là đánh giá về mã đó." }));
      var aff = DT.affiliateBox("stocks"); if (aff) root.appendChild(aff);
      return root;
    });
  };

  // ---------------------------------------------------------------- chi tiết một mã
  DT.views.stock = function (sym) {
    return DT.load("stocks").then(function (data) {
      var row = data.rows.filter(function (x) { return x.symbol === sym; })[0];
      return row ? loadSeries(data, sym).then(function (s) { return [data, row, s]; }) : [data, null, null];
    }).then(function (r) {
      var data = r[0], row = r[1], full = r[2], root = el("section", { class: "view" });
      root.appendChild(el("p", { class: "small" }, el("a", { href: "#co-phieu", text: "‹ Bộ lọc cổ phiếu" })));
      if (!row) { root.appendChild(el("h1", { text: "Không có mã " + sym })); root.appendChild(DT.emptyState("Mã này không nằm trong danh mục theo dõi hiện tại.")); return root; }
      root.appendChild(el("header", {}, [el("div", { class: "row" }, [el("h1", { text: row.symbol }), DT.watchToggle(row.symbol)]), el("p", { class: "lede", text: row.name }),
        el("div", { class: "row", style: { "margin-top": "10px" } }, [row.exchange ? el("span", { class: "tag", text: row.exchange }) : null, el("span", { class: "tag", text: row.sector }), row.vn30 ? el("span", { class: "tag", text: "VN30" }) : null])]));
      function priceTile() { return DT.tile(row.live ? DT.liveNote(data.live) : "Giá đóng cửa · " + fmt.date(row.date), fmt.num(row.price) + " ₫", DT.delta(row.chg_1d, 2)); }
      var pt = priceTile();
      DT.liveListeners.push(function () { var x = priceTile(); pt.replaceWith(x); pt = x; });
      root.appendChild(el("div", { class: "tiles" }, [
        pt,
        DT.tile("1 năm", fmt.pct(row.ret["1Y"])), DT.tile("P/E", ratio(row.pe)), DT.tile("P/B", ratio(row.pb)), DT.tile("ROE", share(row.roe)),
        DT.tile("Cổ tức trên giá", share(row.div_yield)),
        DT.tile("Vốn hoá", row.mcap == null ? "—" : fmt.money(row.mcap * 1e9)), DT.tile("GTGD bình quân 20 phiên", row.adv_20 == null ? "—" : fmt.num(row.adv_20, 1) + " tỷ"),
        DT.tile("Biến động 1 năm", share(row.vol_1y)), DT.tile("Beta 1 năm", row.beta_1y == null ? "—" : fmt.num(row.beta_1y, 2))
      ]));
      var st = { range: "1" }, chartBox = el("div");
      var m50 = data.files ? sma(full.v, 50) : null, m200 = data.files ? sma(full.v, 200) : null;
      function draw() {
        var last = full.t[full.t.length - 1], t0 = st.range === "ALL" ? full.t[0] : last - Math.round(+st.range * 365.25), s = from(full, t0);
        var series = [{ name: row.symbol, color: 1, t: s.t, v: s.v }];
        [[m50, "Trung bình 50 phiên", 3], [m200, "Trung bình 200 phiên", "muted"]].forEach(function (m) {
          if (!m[0]) return;
          var x = from({ t: full.t, v: m[0] }, t0), k = 0; while (k < x.v.length && x.v[k] == null) k++;
          if (x.v.length - k > 1) series.push({ name: m[1], color: m[2], t: x.t.slice(k), v: x.v.slice(k) });
        });
        chartBox.replaceChildren(DT.lineFigure({ title: "Giá đóng cửa " + row.symbol, sub: data.files ? "Đồng mỗi cổ phiếu, đã điều chỉnh cổ tức và chia tách" : "Đồng mỗi cổ phiếu; phần xa hơn 1 năm hiển thị theo tuần",
          series: series, yFmt: function (v) { return fmt.num(v); },
          table: function () { return DT.monthlyTable([{ name: "Giá đóng cửa (₫)", t: s.t, v: s.v }], function (v) { return fmt.num(v); }); } }));
      }
      draw();
      var side = el("div", { class: "panel", style: { "margin-top": "14px", "max-width": "520px" } }, [el("h2", { class: "h3", text: "Vị trí trong biên độ 52 tuần", style: { "margin-bottom": "10px" } }),
        DT.range(row.pos_52w, "Thấp " + fmt.num(row.lo_52w), "Cao " + fmt.num(row.hi_52w))]);
      root.appendChild(el("section", { class: "sec" }, [
        el("div", { class: "controls" }, DT.chips([["0.5", "6 tháng"], ["1", "1 năm"], ["3", "3 năm"], ["ALL", "Toàn bộ"]], st.range, function (v) { st.range = v; draw(); }, "Khoảng thời gian")),
        chartBox, side]));

      // Giao dịch: khối ngoại từng phiên và khối lượng gần đây (chỉ bản dữ liệu thật)
      if (data.files) {
        var figs = [], fr = full.fr || { d: [], v: [] };
        if (fr.d.length > 1) figs.push(DT.barFigure({ title: "Khối ngoại ròng " + fr.d.length + " phiên", sub: "Tỷ đồng; dương là mua ròng", cats: fr.d.map(function (d) { return d.slice(8) + "/" + d.slice(5, 7); }), polarity: true,
          groups: [{ name: "Khối ngoại ròng", color: 1, values: fr.v }], yFmt: function (v) { return fmt.num(v, Math.abs(v) < 10 ? 1 : 0); },
          table: function () { return { head: ["Phiên", "Ròng (tỷ)"], rows: fr.d.map(function (d, i) { return [fmt.date(d), bn(fr.v[i], 2)]; }) }; } }));
        var n = Math.min(60, full.vol.length), vt = full.t.slice(-n), vv = full.vol.slice(-n);
        if (n > 1) figs.push(DT.barFigure({ title: "Khối lượng khớp lệnh " + n + " phiên", sub: "Nghìn cổ phiếu mỗi phiên" + (row.vol_x != null ? "; phiên gần nhất bằng " + fmt.num(row.vol_x, 1) + " lần bình quân 20 phiên trước" : ""), cats: vt.map(function (d) { return fmt.day(d).slice(0, 5); }),
          groups: [{ name: "Khối lượng (nghìn cp)", color: 2, values: vv }], yFmt: function (v) { return fmt.num(v, 0); },
          table: function () { return { head: ["Phiên", "Nghìn cp"], rows: vt.map(function (d, i) { return [fmt.day(d), fmt.num(vv[i], 0)]; }) }; } }));
        if (figs.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Giao dịch gần đây" }), el("div", { class: "figs2" }, figs)]));
      }

      var facts = [["RSI 14 phiên", row.rsi14 == null ? "—" : fmt.num(row.rsi14, 0), "Thang 0 đến 100, so mức tăng với mức giảm bình quân 14 phiên"],
        ["Giá so với trung bình 50 phiên", row.ma50 ? fmt.pct(row.price / row.ma50 - 1, 1) : "—", ""], ["Giá so với trung bình 200 phiên", row.ma200 ? fmt.pct(row.price / row.ma200 - 1, 1) : "—", ""],
        ["So với đỉnh của chuỗi giá", row.dd_now == null ? "—" : fmt.pct(row.dd_now, 1), "Chuỗi tối đa 5 năm, tính từ " + fmt.day(full.t[0])], ["Sụt giảm sâu nhất", row.mdd == null ? "—" : fmt.pct(row.mdd, 1), "Từ đỉnh xuống đáy"],
        ["Nợ trên vốn chủ sở hữu", row.de == null ? "—" : fmt.num(row.de, 2) + " lần", "Với ngân hàng, tiền gửi khách hàng cũng tính là nợ"]];
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Số đo kỹ thuật và rủi ro" }),
        el("div", { class: "tablewrap" }, el("table", { class: "tbl facts" }, el("tbody", {}, facts.map(function (f) { return el("tr", {}, [el("th", { class: "l", scope: "row" }, [f[0], f[2] ? el("span", { class: "sub2", text: f[2] }) : null]), el("td", { class: "num", text: f[1] })]); }))))]));

      // Cùng ngành trong danh mục
      var peers = data.rows.filter(function (x) { return x.sector === row.sector; }).sort(function (a, b) { return (b.mcap || 0) - (a.mcap || 0); }).slice(0, 8);
      if (peers.length > 1 && data.files) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Cùng ngành trong danh mục" }),
        el("div", { class: "tablewrap", tabindex: "0", role: "group", "aria-label": "Bảng cùng ngành, cuộn được" }, el("table", { class: "tbl" }, [
          el("thead", {}, el("tr", {}, ["Mã", "Giá (₫)", "1 ngày", "1 năm", "P/E", "P/B", "ROE", "Vốn hoá (tỷ)"].map(function (h, i) { return el("th", { class: i ? "" : "l", scope: "col", text: h }); }))),
          el("tbody", {}, peers.map(function (x) { return el("tr", {}, [el("th", { class: "l", scope: "row" }, x.symbol === row.symbol ? el("b", { text: x.symbol }) : el("a", { href: "#co-phieu-" + x.symbol, text: x.symbol })), el("td", { class: "num", text: fmt.num(x.price) }), el("td", {}, DT.delta(x.chg_1d, 1, { arrow: false })), el("td", {}, DT.delta(x.ret["1Y"], 1, { arrow: false })), el("td", { class: "num", text: ratio(x.pe) }), el("td", { class: "num", text: ratio(x.pb) }), el("td", { class: "num", text: share(x.roe) }), el("td", { class: "num", text: fmt.num(x.mcap, 0) })]); }))]))]));

      var list = el("div", { class: "mlist", style: { "max-width": "520px" } });
      PCT.forEach(function (p) {
        var v = row.pct[p[0]];
        list.appendChild(el("div", { class: "nm" }, el("span", {}, [el("b", { text: p[1] }), el("span", { class: "small muted", text: " · " + p[2] })])));
        list.appendChild(el("div", { class: "fg", text: v == null ? "—" : fmt.num(v, 0) + "/100" }));
        list.appendChild(el("div", { class: "bar" }, el("i", { style: { width: (v || 0) + "%" } })));
      });
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Đứng ở đâu trong nhóm theo dõi" }), list,
        el("p", { class: "note", text: "Vị trí phần trăm so với " + data.rows.length + " mã trong danh mục, tính từ số liệu quá khứ" + (row.fa_period ? " (báo cáo tài chính kỳ " + row.fa_period + ")" : "") +
          ". Đây là thống kê mô tả, không phải đánh giá triển vọng hay lời khuyên giao dịch." }),
        el("p", { class: "note", text: sourceNote(data) })]));
      return root;
    });
  };
})();
