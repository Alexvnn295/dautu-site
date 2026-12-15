// Trang Kênh đầu tư: bảng tổng hợp, lợi nhuận từng năm, lợi nhuận–biến động, tương quan, thuế.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  var pct = function (x) { return fmt.pct(x, 1); };

  DT.views.channels = function () {
    return DT.loadAll(["channels", "reference"]).then(function (r) {
      var ch = r[0], ref = r[1];
      var root = el("section", { class: "view" });
      root.appendChild(el("header", {}, [
        el("h1", { text: "So sánh các kênh đầu tư" }),
        el("p", { class: "lede", text: "Mỗi kênh trả lợi nhuận theo một cách và bắt nhà đầu tư chịu một kiểu rủi ro. Các bảng dưới đây đặt chúng lên cùng thước đo: lợi nhuận bình quân năm, độ biến động, mức sụt giảm sâu nhất và từng năm một." })
      ]));
      if (!ch.channels.length) { root.appendChild(DT.emptyState("Chưa có dữ liệu so sánh kênh trong lượt cập nhật gần nhất.")); return root; }

      // 1) Bảng tổng hợp
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Tổng hợp đến " + fmt.date(ch.last_day) }), DT.table({
        rows: ch.channels, sortKey: "c5", cols: [
          { key: "name", label: "Kênh", align: "l", val: function (c) { return c.name; },
            cell: function (c) { return el("span", { style: { display: "inline-flex", "align-items": "center", gap: "8px" } }, [el("span", { class: "key box", style: { "--k": DT.slot(c.slot) } }), el("span", { class: "sym", text: c.name })]); } },
          { key: "r1", label: "1 năm", val: function (c) { return c.ret_1y; }, cell: function (c) { return DT.delta(c.ret_1y, 1, { arrow: false }); } },
          { key: "c3", label: "3 năm/năm", title: "Lợi nhuận kép bình quân mỗi năm trong 3 năm gần nhất", val: function (c) { return c.cagr_3y; }, cell: function (c) { return DT.delta(c.cagr_3y, 1, { arrow: false }); } },
          { key: "c5", label: "5 năm/năm", title: "Lợi nhuận kép bình quân mỗi năm trong 5 năm gần nhất", val: function (c) { return c.cagr_5y; }, cell: function (c) { return DT.delta(c.cagr_5y, 1, { arrow: false }); } },
          { key: "c10", label: "10 năm/năm", title: "Lợi nhuận kép bình quân mỗi năm trong 10 năm gần nhất", val: function (c) { return c.cagr_10y; }, cell: function (c) { return DT.delta(c.cagr_10y, 1, { arrow: false }); } },
          { key: "vol", label: "Biến động/năm", title: "Độ lệch chuẩn lợi nhuận tháng, quy năm", val: function (c) { return c.vol; }, cell: function (c) { return fmt.pct(c.vol, 1, false); } },
          { key: "mdd", label: "Sụt giảm sâu nhất", title: "Mức giảm lớn nhất từ đỉnh xuống đáy, tính theo số liệu cuối tháng", firstDir: "asc", val: function (c) { return c.mdd; }, cell: function (c) { return fmt.pct(c.mdd, 1, false); } },
          { key: "best", label: "Năm tốt nhất", val: function (c) { return c.best_year; }, cell: function (c) { return pct(c.best_year); } },
          { key: "worst", label: "Năm xấu nhất", firstDir: "asc", val: function (c) { return c.worst_year; }, cell: function (c) { return pct(c.worst_year); } },
          { key: "pos", label: "Số năm có lãi", val: function (c) { return c.n_years ? c.pos_years / c.n_years : null; }, cell: function (c) { return c.n_years ? c.pos_years + "/" + c.n_years : "—"; } }
        ] }),
        el("p", { class: "note", style: { "margin-top": "8px" }, text: "Bấm vào tiêu đề cột để sắp xếp. Lãi suất tham chiếu không rủi ro: " + fmt.pct(ch.rf, 1, false) + "/năm (" + ch.rf_note + ")." })
      ]));

      // 2) Từng năm
      var years = ch.years.slice(-12), off = ch.years.length - years.length;
      var rows = ch.channels.map(function (c) { return { label: c.name, values: ch.yearly[c.key].slice(off) }; });
      var cpiRow = years.map(function (y) { return ch.cpi[y] != null ? ch.cpi[y] : null; });
      var heat = DT.heatTable({ corner: "Kênh", label: "Bảng lợi nhuận từng năm", cols: years.map(function (y) { return y === ch.ytd_year ? y + "*" : y; }), rows: rows, fmt: function (v) { return fmt.pct(v, 0); }, max: 0.4 });
      if (cpiRow.some(function (v) { return v != null; })) {
        heat.querySelector("tbody").appendChild(el("tr", {}, [el("th", { class: "l", scope: "row", text: "Lạm phát (CPI)", style: { "white-space": "normal" } })].concat(
          cpiRow.map(function (v) { return el("td", { class: "muted", text: v == null ? "—" : fmt.pct(v, 1, false) }); }))));
      }
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Lợi nhuận từng năm" }),
        el("div", { class: "fig" }, [heat, el("div", { class: "legend", style: { "margin-top": "10px" } }, [
          el("span", { style: { display: "inline-flex", "align-items": "center", gap: "7px" } }, [el("span", { class: "key box", style: { "--k": "var(--pos)" } }), "Năm có lãi (đậm hơn = lãi nhiều hơn)"]),
          el("span", { style: { display: "inline-flex", "align-items": "center", gap: "7px" } }, [el("span", { class: "key box", style: { "--k": "var(--neg)" } }), "Năm lỗ"]),
          ch.ytd_year ? el("span", { text: "* " + ch.ytd_year + ": từ đầu năm đến " + fmt.date(ch.last_day) }) : null])])]));

      // 3) Lợi nhuận đi kèm biến động
      var scatterBox = el("div"), period = ch.channels.some(function (c) { return c.cagr_10y != null; }) ? "cagr_10y" : "cagr_5y";
      function drawScatter() {
        var pts = ch.channels.filter(function (c) { return c[period] != null && c.vol != null; }).map(function (c) { return { name: c.name, x: c.vol, y: c[period] }; });
        var label = period === "cagr_10y" ? "10 năm" : "5 năm";
        scatterBox.replaceChildren(pts.length >= 2 ? DT.scatterFigure({
          title: "Lợi nhuận bình quân " + label + " so với độ biến động", sub: "Càng sang phải càng dao động mạnh; càng lên cao lợi nhuận càng lớn",
          points: pts, xName: "Biến động mỗi năm", yName: "Lợi nhuận bình quân mỗi năm", height: 380,
          xFmt: function (v) { return fmt.pct(v, 0, false); }, yFmt: function (v) { return fmt.pct(v, 0); },
          table: function () { return { head: ["Kênh", "Biến động/năm", "Lợi nhuận/năm"], rows: pts.map(function (p) { return [p.name, fmt.pct(p.x, 1, false), fmt.pct(p.y, 1)]; }) }; }
        }) : DT.emptyState("Chưa đủ số liệu " + label + " để so sánh."));
      }
      drawScatter();
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Lợi nhuận đi kèm biến động" }),
        el("div", { class: "controls" }, DT.chips([["cagr_5y", "5 năm"], ["cagr_10y", "10 năm"]], period, function (v) { period = v; drawScatter(); }, "Giai đoạn")),
        scatterBox]));

      // 4) Tương quan
      if (ch.corr) {
        var names = {}; ch.channels.forEach(function (c) { names[c.key] = c.name; });
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Các kênh có đi cùng nhau không?" }),
          el("p", { class: "lede", style: { "margin-bottom": "12px" }, text: "Hệ số tương quan lợi nhuận tháng, từ " + ch.corr.from + " đến " + ch.corr.to + ". Gần +1: thường tăng giảm cùng lúc. Gần 0: gần như không liên quan. Âm: hay đi ngược nhau, nên giúp danh mục bớt dao động." }),
          el("div", { class: "fig" }, DT.heatTable({ corner: "Kênh", label: "Bảng tương quan", cols: ch.corr.keys.map(function (k) { return names[k]; }),
            rows: ch.corr.keys.map(function (k, i) { return { label: names[k], values: ch.corr.matrix[i] }; }), fmt: function (v) { return fmt.num(v, 2); }, max: 1 }))]));
      }

      // 5) Cách tính từng kênh + thuế
      var defs = el("div", { class: "prose" });
      ch.channels.forEach(function (c) {
        defs.appendChild(el("p", {}, [el("b", { text: c.name + ". " }), (c.note ? c.note + " " : "") + "Số liệu từ " + fmt.date(c.first) + " đến " + fmt.date(c.last) +
          (ch.sources && ch.sources[c.key] ? "; nguồn: " + ch.sources[c.key] + "." : ".")]));
      });
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Mỗi kênh được tính thế nào" }), defs]));
      if (ref.taxes && ref.taxes.length) {
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Thuế thu nhập cá nhân theo kênh" }),
          DT.plainTable({ text: true, head: ["Khoản thu nhập", "Cách tính", "Căn cứ"], rows: ref.taxes.map(function (t) {
            return [t.item, t.rule, el("span", { class: "muted", text: t.basis })];
          }) }),
          el("p", { class: "note", style: { "margin-top": "8px" }, text: "Đối chiếu văn bản ngày " + fmt.date(ref.updated) + ". Đây là tóm tắt để tham khảo, không thay cho tư vấn thuế." })]));
      }
      return root;
    });
  };
})();
