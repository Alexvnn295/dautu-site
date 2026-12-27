// Biểu đồ: vỏ <figure> chung (tiêu đề, chú giải, bảng số liệu đi kèm) + các kiểu đường, cột, điểm phân tán, bảng nhiệt.
// Quy ước: nét 2px, cột ≤ 24px bo 4px ở đầu dữ liệu, lưới mảnh liền nét, chữ dùng màu chữ, tooltip liệt kê mọi chuỗi.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;

  // Sổ các biểu đồ đang sống; quét bỏ những cái đã rời trang để ECharts không giữ bộ nhớ.
  DT.charts = [];
  DT.sweepCharts = function () {
    DT.charts = DT.charts.filter(function (c) { if (c.canvas.isConnected) return true; c.dispose(); return false; });
  };

  function colorOf(tk, c) { return c === "muted" ? tk["muted-series"] : tk["s" + (c || 1)] || tk.s1; }

  // Vỏ hình: figcaption (tiêu đề, phụ đề) · chú giải · vùng vẽ · chân (ghi chú + nút bảng số liệu)
  function shell(o) {
    var fig = el("figure", { class: "fig" });
    fig.appendChild(el("figcaption", {}, [el("div", { class: "figtitle", text: o.title }), o.sub ? el("div", { class: "sub", text: o.sub }) : null]));
    var legend = el("div", { class: "legend" }), canvas = el("div", { class: "canvas", role: "img", "aria-label": o.title });
    if (o.height) canvas.style.height = o.height + "px";
    var tableBox = el("div", { hidden: true, style: { "margin-top": "10px" } });
    var btn = o.table ? el("button", { type: "button", class: "btn quiet small", "aria-expanded": "false", text: "Xem bảng số liệu",
      onclick: function () {
        var open = tableBox.hidden;
        if (open) tableBox.replaceChildren(DT.plainTable(o.table()));
        tableBox.hidden = !open;
        btn.setAttribute("aria-expanded", String(open));
        btn.textContent = open ? "Ẩn bảng số liệu" : "Xem bảng số liệu";
      } }) : null;
    fig.appendChild(legend); fig.appendChild(canvas);
    fig.appendChild(el("div", { class: "foot" }, [o.note ? el("div", { class: "note", text: o.note }) : el("span"), btn]));
    fig.appendChild(tableBox);
    return { fig: fig, legend: legend, canvas: canvas };
  }

  // Gắn ECharts vào vùng vẽ; tự vẽ lại khi đổi kích thước hoặc đổi giao diện sáng/tối.
  function mount(sh, build) {
    if (!window.echarts) {
      sh.canvas.replaceChildren(el("div", { class: "note", text: "Thiếu thư viện biểu đồ; dùng “Xem bảng số liệu” bên dưới." }));
      sh.canvas.style.height = "auto";
      return sh.fig;
    }
    var chart = null;
    function draw() {
      if (!sh.canvas.isConnected) return;
      if (!chart) {
        chart = window.echarts.init(sh.canvas, null, { renderer: "canvas" });
        DT.charts.push({ canvas: sh.canvas, dispose: function () { if (chart) { chart.dispose(); chart = null; } } });
      }
      chart.setOption(build(DT.tokens(), sh.canvas.clientWidth), true);
    }
    requestAnimationFrame(draw);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(draw);   // đo lại nhãn trục khi phông chữ đã tải
    if (window.ResizeObserver) new ResizeObserver(function () { if (chart) chart.resize(); }).observe(sh.canvas);
    DT.themeListeners.push(draw);
    sh.fig.redraw = draw;
    sh.fig.chart = function () { return chart; };
    return sh.fig;
  }

  function baseOption(tk) {
    return {
      animation: false, useUTC: true,
      textStyle: { fontFamily: getComputedStyle(document.body).fontFamily, color: tk["ink-2"] },
      grid: { left: 8, right: 14, top: 12, bottom: 4, containLabel: true },
      legend: { show: false },
      tooltip: {
        confine: true, backgroundColor: tk.surface, borderColor: tk["line-2"], borderWidth: 1, padding: [8, 10],
        textStyle: { color: tk.ink, fontSize: 13 }, extraCssText: "box-shadow:none;border-radius:6px;"
      }
    };
  }
  function axisStyle(tk) {
    return {
      axisLine: { lineStyle: { color: tk["line-2"] } }, axisTick: { show: false },
      axisLabel: { color: tk["ink-2"], fontSize: 12 }, splitLine: { lineStyle: { color: tk.line, type: "solid", width: 1 } }
    };
  }
  // Tooltip dựng bằng DOM (tên chuỗi là dữ liệu ngoài → không ghép chuỗi HTML). Giá trị đậm, tên nhạt.
  function tipBox(head, rows) {
    var box = el("div", { style: { "min-width": "150px" } }, el("div", { class: "small muted", text: head, style: { "margin-bottom": "4px" } }));
    rows.forEach(function (r) {
      box.appendChild(el("div", { style: { display: "flex", "align-items": "center", gap: "8px", "justify-content": "space-between" } }, [
        el("span", { style: { display: "inline-flex", "align-items": "center", gap: "6px" } },
          [el("i", { style: { display: "inline-block", width: "12px", "border-top": "3px solid " + r.color } }), el("span", { class: "muted", text: r.name })]),
        el("b", { class: "num", text: r.value })]));
    });
    return box;
  }

  // ---- Đường theo thời gian ---------------------------------------------------
  // o.series: [{name, color: 1..8 | "muted", t: [số ngày], v: [giá trị]}]
  DT.lineFigure = function (o) {
    var sh = shell(o), hidden = {};
    o.series.forEach(function (s) { if (s.hidden) hidden[s.name] = true; });
    if (o.series.length > 1) {
      o.series.forEach(function (s) {
        var b = el("button", { type: "button", "aria-pressed": String(!hidden[s.name]), onclick: function () {
          hidden[s.name] = !hidden[s.name];
          b.setAttribute("aria-pressed", String(!hidden[s.name]));
          sh.fig.redraw();
        } }, [el("span", { class: "key", style: { "--k": s.color === "muted" ? "var(--muted-series)" : DT.slot(s.color || 1) } }), s.name]);
        sh.legend.appendChild(b);
      });
    }
    return mount(sh, function (tk, width) {
      var shown = o.series.filter(function (s) { return !hidden[s.name]; });
      var labels = o.endLabels && shown.length <= 4 && width > 560;
      var opt = baseOption(tk);
      if (labels) opt.grid.right = 12 + Math.min(170, Math.max.apply(null, shown.map(function (s) { return s.name.length; })) * 7.2);
      opt.xAxis = Object.assign({ type: "time" }, axisStyle(tk), { splitLine: { show: false },
        axisLabel: { color: tk["ink-2"], fontSize: 12, hideOverlap: true,
          formatter: { year: "{yyyy}", month: "{M}/{yy}", day: "{d}/{M}", hour: "{d}/{M}", minute: "{d}/{M}" } } });
      opt.yAxis = Object.assign({ type: o.log ? "log" : "value", scale: true }, axisStyle(tk),
        { axisLine: { show: false }, axisLabel: { color: tk["ink-2"], fontSize: 12, formatter: o.yFmt } });
      opt.tooltip.trigger = "axis";
      opt.tooltip.axisPointer = { type: "line", lineStyle: { color: tk["line-2"], width: 1, type: "solid" } };
      opt.tooltip.formatter = function (ps) {
        if (!ps.length) return "";
        return tipBox(fmt.day(Math.round(ps[0].value[0] / DT.DAY)), ps.map(function (p) {
          return { color: p.color, name: p.seriesName, value: o.tipFmt ? o.tipFmt(p.value[1]) : o.yFmt(p.value[1]) };
        }));
      };
      opt.series = shown.map(function (s) {
        var c = colorOf(tk, s.color), data = s.t.map(function (d, i) { return [d * DT.DAY, s.v[i]]; });
        var last = data[data.length - 1];
        return {
          type: "line", name: s.name, data: data, showSymbol: false, sampling: "lttb", connectNulls: false,
          lineStyle: { width: 2, color: c, join: "round", cap: "round" }, itemStyle: { color: c },
          areaStyle: o.area && shown.length === 1 ? { color: c, opacity: 0.1 } : undefined,
          emphasis: { disabled: true },
          endLabel: labels ? { show: true, formatter: "{a}", color: tk["ink-2"], fontSize: 12, distance: 8 } : undefined,
          labelLayout: labels ? { moveOverlap: "shiftY" } : undefined,
          markPoint: last ? { symbol: "circle", symbolSize: 9, silent: true, label: { show: false }, data: [{ coord: last }],
            itemStyle: { color: c, borderColor: tk.surface, borderWidth: 2 } } : undefined,
          markLine: o.refLine != null && s === shown[0] ? { silent: true, symbol: "none", label: { show: false },
            lineStyle: { color: tk["line-2"], width: 1, type: "solid" }, data: [{ yAxis: o.refLine }] } : undefined
        };
      });
      return opt;
    });
  };

  // ---- Cột --------------------------------------------------------------------
  // o.cats: nhãn; o.groups: [{name, color, values}] (một nhóm = một màu); o.polarity: tô theo dấu âm/dương; o.stack
  DT.barFigure = function (o) {
    var sh = shell(o);
    if (o.groups.length > 1) {
      o.groups.forEach(function (g) {
        sh.legend.appendChild(el("span", { style: { display: "inline-flex", "align-items": "center", gap: "7px" } },
          [el("span", { class: "key box", style: { "--k": DT.slot(g.color || 1) } }), g.name]));
      });
    }
    return mount(sh, function (tk) {
      var opt = baseOption(tk), few = o.cats.length <= 14 && o.groups.length === 1;
      opt.xAxis = Object.assign({ type: "category", data: o.cats }, axisStyle(tk), { splitLine: { show: false },
        axisLabel: { color: tk["ink-2"], fontSize: 12, hideOverlap: true } });
      opt.yAxis = Object.assign({ type: "value" }, axisStyle(tk), { axisLine: { show: false },
        axisLabel: { color: tk["ink-2"], fontSize: 12, formatter: o.yFmt } });
      opt.tooltip.trigger = "axis";
      opt.tooltip.axisPointer = { type: "shadow", shadowStyle: { color: tk.line, opacity: 0.5 } };
      opt.tooltip.formatter = function (ps) {
        var rows = ps.filter(function (p) { return p.value != null; }).map(function (p) {
          return { color: p.color, name: p.seriesName, value: o.yFmt(p.value) };
        });
        if (o.stack && rows.length > 1) rows.push({ color: "transparent", name: "Tổng", value: o.yFmt(ps.reduce(function (a, p) { return a + (p.value || 0); }, 0)) });
        return tipBox(String(ps[0].axisValueLabel), rows);
      };
      opt.series = o.groups.map(function (g, gi) {
        var c = colorOf(tk, g.color), top = !o.stack || gi === o.groups.length - 1;
        return {
          type: "bar", name: g.name, stack: o.stack ? "s" : undefined, barMaxWidth: 24, barGap: "12%",
          data: g.values.map(function (v) {
            var col = o.polarity ? (v >= 0 ? tk.pos : tk.neg) : c;
            return { value: v, label: { position: v < 0 ? "bottom" : "top" },
              itemStyle: { color: col, borderRadius: !top ? 0 : v >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4],
                borderColor: tk.surface, borderWidth: o.stack ? 1 : 0 } };
          }),
          label: few && o.labels !== false ? { show: true, position: "top", color: tk["ink-2"], fontSize: 11.5,
            formatter: function (p) { return p.value == null ? "" : o.yFmt(p.value); } } : { show: false },
          emphasis: { itemStyle: { opacity: 0.82 } }
        };
      });
      return opt;
    });
  };

  // ---- Điểm phân tán (một màu, tên ghi trực tiếp) --------------------------------
  DT.scatterFigure = function (o) {
    var sh = shell(o);
    // Màn hẹp không đủ chỗ ghi tên cạnh từng điểm: đánh số điểm và ghi tên theo số ở chú giải.
    o.points.forEach(function (p, i) {
      sh.legend.appendChild(el("span", {}, [el("b", { class: "num", text: (i + 1) + " " }), p.name]));
    });
    return mount(sh, function (tk, width) {
      var opt = baseOption(tk), placed = [], narrow = width < 560;
      sh.legend.hidden = !narrow;
      // Xếp nhãn tham lam: thử phải → trái → trên → dưới, lấy vị trí đầu tiên không đè lên nhãn/điểm đã đặt và không tràn khung.
      function layout(p) {
        if (p.dataIndex === 0) placed = [];
        var r = p.rect, w = p.labelRect.width, h = p.labelRect.height, gap = 6, cx = r.x + r.width / 2, cy = r.y + r.height / 2;
        var cands = [
          { x: r.x + r.width + gap, y: cy, align: "left", verticalAlign: "middle" },
          { x: r.x - gap, y: cy, align: "right", verticalAlign: "middle" },
          { x: cx, y: r.y - gap, align: "center", verticalAlign: "bottom" },
          { x: cx, y: r.y + r.height + gap, align: "center", verticalAlign: "top" }
        ];
        function box(c) {
          var x0 = c.align === "left" ? c.x : c.align === "right" ? c.x - w : c.x - w / 2;
          var y0 = c.verticalAlign === "middle" ? c.y - h / 2 : c.verticalAlign === "bottom" ? c.y - h : c.y;
          return [x0, y0, x0 + w, y0 + h];
        }
        function free(b) {
          if (b[0] < 0 || b[2] > width) return false;
          return !placed.some(function (q) { return b[0] < q[2] + 3 && b[2] > q[0] - 3 && b[1] < q[3] + 2 && b[3] > q[1] - 2; });
        }
        var pick = cands[0];
        for (var i = 0; i < cands.length; i++) { if (free(box(cands[i]))) { pick = cands[i]; break; } }
        placed.push(box(pick), [r.x, r.y, r.x + r.width, r.y + r.height]);
        return pick;
      }
      opt.grid = { left: 8, right: 24, top: 34, bottom: 28, containLabel: true };
      var ax = function (f) { return Object.assign({ type: "value", scale: true }, axisStyle(tk), { axisLabel: { color: tk["ink-2"], fontSize: 12, formatter: f } }); };
      var nameStyle = { color: tk["ink-2"], fontSize: 12 };
      opt.xAxis = Object.assign(ax(o.xFmt), { name: o.xName, nameLocation: "middle", nameGap: 30, nameTextStyle: nameStyle });
      opt.yAxis = Object.assign(ax(o.yFmt), { name: o.yName, nameLocation: "end", nameGap: 14, nameTextStyle: Object.assign({ align: "left" }, nameStyle) });
      opt.tooltip.trigger = "item";
      opt.tooltip.formatter = function (p) {
        return tipBox(p.data.name, [{ color: tk.s1, name: o.xName, value: o.xFmt(p.data.value[0]) },
          { color: tk.s1, name: o.yName, value: o.yFmt(p.data.value[1]) }]);
      };
      opt.series = [{
        type: "scatter", symbolSize: 12, data: o.points.map(function (p) { return { name: p.name, value: [p.x, p.y] }; }),
        itemStyle: { color: tk.s1, borderColor: tk.surface, borderWidth: 2 },
        label: { show: true, position: "right", distance: 6, color: tk.ink, fontSize: 12, fontWeight: narrow ? 600 : 400,
          formatter: function (p) { return narrow ? String(p.dataIndex + 1) : p.data.name; } },
        labelLayout: layout,                                       // mỗi điểm luôn có tên, không ẩn nhãn khi chật
        emphasis: { scale: 1.5 }
      }];
      return opt;
    });
  };

  // ---- Bảng nhiệt hai cực (xanh dương = dương, đỏ = âm, xám = quanh 0) ------------
  // o: {corner, cols: [..], rows: [{label, key?, values: [..]}], fmt, max}
  DT.heatTable = function (o) {
    var max = o.max || Math.max.apply(null, o.rows.map(function (r) {
      return Math.max.apply(null, r.values.map(function (v) { return v == null ? 0 : Math.abs(v); }));
    })) || 1;
    var cells = [];
    function cell(v, tip) {
      if (v == null || !isFinite(v)) return el("td", { class: "muted", text: "—" });
      var td = el("td", { title: tip, text: o.fmt(v) });
      cells.push([td, v]);
      return td;
    }
    // Tô nền theo trị số rồi chọn màu chữ theo chính nền đó, để ô nào cũng đạt tương phản AA ở cả hai giao diện.
    function paint() {
      var tk = DT.tokens();
      cells.forEach(function (c) {
        var k = Math.min(1, Math.abs(c[1]) / max), bg = DT.mix(c[1] >= 0 ? tk.pos : tk.neg, tk.mid, (12 + k * 78) / 100);
        c[0].style.background = DT.css(bg);
        c[0].style.color = DT.inkOn(bg);
      });
    }
    var node = el("div", { class: "tablewrap", tabindex: "0", role: "group", "aria-label": (o.label || "Bảng màu theo trị số") + ", cuộn được bằng bàn phím" }, el("table", { class: "tbl heat" }, [
      el("thead", {}, el("tr", {}, [el("th", { class: "l", scope: "col", text: o.corner || "Kênh" })].concat(
        o.cols.map(function (c) { return el("th", { scope: "col", text: String(c), style: { "text-align": "center" } }); })))),
      el("tbody", {}, o.rows.map(function (r) {
        return el("tr", {}, [el("th", { class: "l", scope: "row", text: r.label, style: { "white-space": "normal", "min-width": "150px" } })].concat(
          r.values.map(function (v, i) { return cell(v, r.label + " · " + o.cols[i]); })));
      }))
    ]));
    paint();
    DT.themeListeners.push(paint);
    return node;
  };

  // ---- Bản đồ nhiệt: ô lớn theo quy mô, màu theo biến động (hai cực, xám quanh 0) -----------------
  // o: {title, sub, groups: [{name, items: [{name, full, size, chg, href}]}], max, sizeName, sizeFmt, chgName, chgFmt, table}
  DT.treemapFigure = function (o) {
    var sh = shell(o);
    var fig = mount(sh, function (tk, width) {
      var opt = baseOption(tk), narrow = width < 560, total = 0;
      o.groups.forEach(function (g) { g.items.forEach(function (it) { total += it.size; }); });
      var area = width * (o.height || 320) * 0.9 / (total || 1);                 // điểm ảnh vuông cho mỗi đơn vị quy mô
      function node(it) {
        var side = Math.sqrt(it.size * area);                                    // ô nhỏ: chỉ ghi mã; quá nhỏ: không ghi chữ
        it.lab = side < (narrow ? 30 : 32) ? 0 : side < (narrow ? 56 : 70) ? 1 : 2;
        var k = it.chg == null ? 0 : Math.min(1, Math.abs(it.chg) / o.max);
        var bg = DT.mix(it.chg >= 0 ? tk.pos : tk.neg, tk.mid, it.chg ? (12 + k * 78) / 100 : 0);
        return { name: it.name, value: it.size, item: it, itemStyle: { color: DT.css(bg) }, label: { color: DT.inkOn(bg) } };
      }
      delete opt.grid;
      opt.tooltip.formatter = function (p) {
        var it = p.data && p.data.item;
        if (!it) return tipBox(p.name, [{ color: "transparent", name: o.sizeName, value: o.sizeFmt(p.value) }]);
        return tipBox(it.name + " · " + it.full, [{ color: p.color, name: o.chgName, value: it.chg == null ? "—" : o.chgFmt(it.chg) }, { color: "transparent", name: o.sizeName, value: o.sizeFmt(it.size) }]);
      };
      opt.series = [{
        type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false }, left: 0, right: 0, top: 0, bottom: 0, animation: false,
        squareRatio: 0.9, visibleMin: 1, childrenVisibleMin: 1,
        label: { show: true, fontSize: narrow ? 11 : 12.5, lineHeight: narrow ? 13 : 16, overflow: "truncate",
          formatter: function (p) { var it = p.data.item; return !it ? p.name : !it.lab ? "" : it.name + (it.lab < 2 || it.chg == null ? "" : "\n" + o.chgFmt(it.chg)); } },
        upperLabel: { show: true, height: narrow ? 17 : 20, color: tk.ink, fontSize: narrow ? 10.5 : 12, fontWeight: 600, overflow: "truncate" },
        itemStyle: { borderColor: tk.surface, borderWidth: 1, gapWidth: 1 },
        levels: [{ itemStyle: { borderColor: tk.surface, borderWidth: 0, gapWidth: 4 }, upperLabel: { show: false } },
          { itemStyle: { borderColor: tk.surface, borderWidth: 1, gapWidth: 1, color: tk.surface } }, {}],
        data: o.groups.map(function (g) { return { name: g.name, children: g.items.map(node) }; })
      }];
      return opt;
    });
    // Bấm vào ô mở trang chi tiết; người dùng bàn phím dùng bảng số liệu (có liên kết từng mã).
    var draw = fig.redraw, bound = null;
    function bind() { var c = fig.chart && fig.chart(); if (c && c !== bound) { bound = c; c.on("click", function (p) { if (p.data && p.data.item) location.hash = p.data.item.href; }); } }
    if (draw) requestAnimationFrame(function () { requestAnimationFrame(bind); });
    return fig;
  };

  // Thanh phân đoạn cao (một tổng chia ≤ 6 phần) + chú giải tên.
  DT.segBar = function (parts) {
    var total = parts.reduce(function (a, p) { return a + p.value; }, 0) || 1, box = el("div");
    var bar = el("div", { class: "seg", role: "img", "aria-label": parts.map(function (p) { return p.name + " " + fmt.pct(p.value / total, 0, false); }).join(", ") });
    var legend = el("div", { class: "legend" });
    var spans = [];
    function paint() { var tk = DT.tokens(); spans.forEach(function (s) { s[0].style.color = DT.inkOn(tk["s" + s[1]]); }); }
    parts.forEach(function (p, i) {
      var share = p.value / total;
      if (share <= 0) return;
      var span = el("span", { style: { flex: share + " 1 0", background: DT.slot(i + 1) },
        title: p.name + ": " + fmt.pct(share, 1, false), text: share >= 0.09 ? fmt.pct(share, 0, false) : "" });
      spans.push([span, ((i % 8) + 1)]);
      bar.appendChild(span);
      legend.appendChild(el("span", { style: { display: "inline-flex", "align-items": "center", gap: "7px" } },
        [el("span", { class: "key box", style: { "--k": DT.slot(i + 1) } }), p.name + " " + fmt.pct(share, 1, false)]));
    });
    paint();
    DT.themeListeners.push(paint);
    box.appendChild(bar); box.appendChild(legend);
    return box;
  };
})();
