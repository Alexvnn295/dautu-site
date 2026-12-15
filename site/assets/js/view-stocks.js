// Trang Cổ phiếu: bộ lọc theo ngành, định giá, hiệu quả, thanh khoản + trang chi tiết từng mã.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  var PCT = [["value", "Định giá", "P/E, P/B thấp và cổ tức cao so với nhóm"], ["quality", "Hiệu quả", "ROE, ROA cao so với nhóm"],
    ["momentum", "Đà giá", "Lợi nhuận 12 tháng (bỏ tháng gần nhất) cao so với nhóm"], ["stability", "Ổn định", "Biến động giá 1 năm thấp so với nhóm"]];
  var ratio = function (x) { return x == null ? "—" : fmt.num(x, 1); };
  var share = function (x) { return fmt.pct(x, 1, false); };

  DT.views.stocks = function () {
    return DT.load("stocks").then(function (data) {
      var root = el("section", { class: "view" });
      root.appendChild(el("header", {}, [
        el("h1", { text: "Bộ lọc cổ phiếu" }),
        el("p", { class: "lede", text: data.rows.length ? data.rows.length + " mã trong rổ theo dõi, giá đóng cửa đến " + fmt.date(data.asof) +
          ". Mỗi cột là một phép đo trên số liệu quá khứ. Bốn cột cuối cho biết mã đứng ở đâu trong nhóm (0 thấp nhất, 100 cao nhất) theo từng tiêu chí." : "" })
      ]));
      if (!data.rows.length) { root.appendChild(DT.emptyState("Chưa lấy được dữ liệu cổ phiếu trong lượt cập nhật gần nhất.")); return root; }
      var st = { sector: "ALL", ex: "ALL", q: "", pe: null, roe: null, adv: null, ma: false };
      var sectors = Array.from(new Set(data.rows.map(function (r) { return r.sector; }))).sort(function (a, b) { return a.localeCompare(b, "vi"); });
      var exs = Array.from(new Set(data.rows.map(function (r) { return r.exchange; }).filter(Boolean)));
      function filtered() {
        var q = st.q.trim().toLowerCase();
        return data.rows.filter(function (r) {
          return (st.sector === "ALL" || r.sector === st.sector) && (st.ex === "ALL" || r.exchange === st.ex) &&
            (!q || (r.symbol + " " + r.name).toLowerCase().indexOf(q) >= 0) &&
            (st.pe == null || (r.pe != null && r.pe > 0 && r.pe <= st.pe)) &&
            (st.roe == null || (r.roe != null && r.roe * 100 >= st.roe)) &&
            (st.adv == null || (r.adv_20 != null && r.adv_20 >= st.adv)) &&
            (!st.ma || (r.ma200 != null && r.price > r.ma200));
        });
      }
      var cols = [
        { key: "sym", label: "Mã", align: "l", val: function (r) { return r.symbol; }, cell: function (r) {
          return el("span", {}, [el("a", { class: "sym", href: "#co-phieu-" + r.symbol, text: r.symbol }), el("span", { class: "sub2", text: r.name })]); } },
        { key: "sec", label: "Ngành", align: "l", val: function (r) { return r.sector; } },
        { key: "px", label: "Giá (₫)", val: function (r) { return r.price; }, cell: function (r) { return fmt.num(r.price); } },
        { key: "d1", label: "1 ngày", val: function (r) { return r.chg_1d; }, cell: function (r) { return DT.delta(r.chg_1d, 1, { arrow: false }); } },
        { key: "m1", label: "1 tháng", val: function (r) { return r.ret["1M"]; }, cell: function (r) { return DT.delta(r.ret["1M"], 1, { arrow: false }); } },
        { key: "y1", label: "1 năm", val: function (r) { return r.ret["1Y"]; }, cell: function (r) { return DT.delta(r.ret["1Y"], 1, { arrow: false }); } },
        { key: "pe", label: "P/E", firstDir: "asc", title: "Giá trên lợi nhuận mỗi cổ phiếu", val: function (r) { return r.pe; }, cell: function (r) { return ratio(r.pe); } },
        { key: "pb", label: "P/B", firstDir: "asc", title: "Giá trên giá trị sổ sách mỗi cổ phiếu", val: function (r) { return r.pb; }, cell: function (r) { return ratio(r.pb); } },
        { key: "roe", label: "ROE", title: "Lợi nhuận trên vốn chủ sở hữu", val: function (r) { return r.roe; }, cell: function (r) { return share(r.roe); } },
        { key: "dy", label: "Cổ tức", title: "Cổ tức tiền mặt 12 tháng trên giá", val: function (r) { return r.div_yield; }, cell: function (r) { return share(r.div_yield); } },
        { key: "vol", label: "Biến động", firstDir: "asc", title: "Độ lệch chuẩn lợi nhuận 1 năm, quy năm", val: function (r) { return r.vol_1y; }, cell: function (r) { return share(r.vol_1y); } },
        { key: "adv", label: "GTGD 20 phiên (tỷ)", title: "Giá trị giao dịch bình quân mỗi phiên", val: function (r) { return r.adv_20; }, cell: function (r) { return fmt.num(r.adv_20, 1); } },
        { key: "pos", label: "Trong biên độ 52 tuần", val: function (r) { return r.pos_52w; }, cell: function (r) { return DT.pbar(r.pos_52w == null ? null : r.pos_52w * 100); } }
      ].concat(PCT.map(function (p) {
        return { key: p[0], label: p[1], title: p[2], val: function (r) { return r.pct[p[0]]; }, cell: function (r) { return DT.pbar(r.pct[p[0]]); } };
      }));
      var table = DT.table({ rows: filtered(), sortKey: "adv", cols: cols });
      var count = el("p", { class: "small muted", "aria-live": "polite" });
      function update() { var rows = filtered(); table.update(rows); count.textContent = rows.length + "/" + data.rows.length + " mã khớp bộ lọc"; }
      function numField(label, id, key, ph) {
        var inp = el("input", { id: id, type: "number", step: "any", placeholder: ph, inputmode: "decimal", oninput: function () { st[key] = inp.value === "" ? null : +inp.value; update(); } });
        return DT.field(label, inp);
      }
      var search = el("input", { id: "st-q", type: "search", placeholder: "Mã hoặc tên công ty", oninput: function () { st.q = search.value; update(); } });
      root.appendChild(el("div", { class: "controls" }, [
        DT.field("Ngành", DT.select("st-sector", [["ALL", "Tất cả ngành"]].concat(sectors.map(function (s) { return [s, s]; })), "ALL", function (v) { st.sector = v; update(); })),
        exs.length > 1 ? DT.field("Sàn", DT.select("st-ex", [["ALL", "Tất cả"]].concat(exs.map(function (e) { return [e, e]; })), "ALL", function (v) { st.ex = v; update(); })) : null,
        DT.field("Tìm mã", search),
        numField("P/E tối đa", "st-pe", "pe", "ví dụ 15"), numField("ROE tối thiểu (%)", "st-roe", "roe", "ví dụ 15"),
        numField("GTGD tối thiểu (tỷ/phiên)", "st-adv", "adv", "ví dụ 20"),
        el("label", { class: "check" }, [el("input", { id: "st-ma", type: "checkbox", onchange: function (e) { st.ma = e.target.checked; update(); } }), "Giá trên trung bình 200 phiên"])
      ]));
      root.appendChild(count); root.appendChild(table); update();
      root.appendChild(el("p", { class: "note", style: { "margin-top": "14px" }, text:
        "Giá: " + (data.source || "chưa rõ nguồn") + ". Chỉ số cơ bản: " + (data.ratios_source || "chưa có") + (data.ratios_date ? ", cập nhật " + fmt.date(data.ratios_date) : "") +
        ". Bảng này là công cụ tra cứu và sàng lọc; nó không cho biết mã nào phù hợp với bạn." }));
      var aff = DT.affiliateBox("stocks"); if (aff) root.appendChild(aff);
      return root;
    });
  };

  DT.views.stock = function (sym) {
    return DT.loadAll(["stocks", "series_stocks"]).then(function (r) {
      var data = r[0], row = data.rows.filter(function (x) { return x.symbol === sym; })[0];
      var root = el("section", { class: "view" });
      root.appendChild(el("p", { class: "small" }, el("a", { href: "#co-phieu", text: "‹ Bộ lọc cổ phiếu" })));
      if (!row) { root.appendChild(el("h1", { text: "Không có mã " + sym })); root.appendChild(DT.emptyState("Mã này không nằm trong rổ theo dõi hiện tại.")); return root; }
      var full = DT.joinSeries(r[1][sym]);
      root.appendChild(el("header", {}, [el("h1", { text: row.symbol }), el("p", { class: "lede", text: row.name }),
        el("div", { class: "row", style: { "margin-top": "10px" } }, [row.exchange ? el("span", { class: "tag", text: row.exchange }) : null, el("span", { class: "tag", text: row.sector })])]));
      root.appendChild(el("div", { class: "tiles" }, [
        DT.tile("Giá đóng cửa · " + fmt.date(row.date), fmt.num(row.price) + " ₫", DT.delta(row.chg_1d, 2)),
        DT.tile("1 năm", fmt.pct(row.ret["1Y"])), DT.tile("P/E", ratio(row.pe)), DT.tile("P/B", ratio(row.pb)), DT.tile("ROE", share(row.roe)),
        DT.tile("Vốn hoá", row.mcap == null ? "—" : fmt.money(row.mcap * 1e9)), DT.tile("GTGD bình quân 20 phiên", row.adv_20 == null ? "—" : fmt.num(row.adv_20, 1) + " tỷ"),
        DT.tile("Biến động 1 năm", share(row.vol_1y)), DT.tile("Beta 1 năm", row.beta_1y == null ? "—" : fmt.num(row.beta_1y, 2))
      ]));
      var st = { range: "1" }, chartBox = el("div");
      function draw() {
        var last = full.t[full.t.length - 1], s = DT.sliceSeries(full, st.range === "ALL" ? full.t[0] : last - Math.round(+st.range * 365.25));
        chartBox.replaceChildren(DT.lineFigure({ title: "Giá đóng cửa " + row.symbol, sub: "Đồng mỗi cổ phiếu; phần xa hơn 1 năm hiển thị theo tuần",
          series: [{ name: row.symbol, color: 1, t: s.t, v: s.v }], yFmt: function (v) { return fmt.num(v); },
          table: function () { return DT.monthlyTable([{ name: "Giá đóng cửa (₫)", t: s.t, v: s.v }], function (v) { return fmt.num(v); }); } }));
      }
      draw();
      root.appendChild(el("section", { class: "sec" }, [
        el("div", { class: "controls" }, DT.chips([["0.5", "6 tháng"], ["1", "1 năm"], ["3", "3 năm"], ["ALL", "Toàn bộ"]], st.range, function (v) { st.range = v; draw(); }, "Khoảng thời gian")),
        chartBox,
        el("div", { class: "panel", style: { "margin-top": "14px", "max-width": "520px" } }, [el("h2", { class: "h3", text: "Vị trí trong biên độ 52 tuần", style: { "margin-bottom": "10px" } }),
          DT.range(row.pos_52w, "Thấp " + fmt.num(row.lo_52w), "Cao " + fmt.num(row.hi_52w))])]));
      var list = el("div", { class: "mlist", style: { "max-width": "520px" } });
      PCT.forEach(function (p) {
        var v = row.pct[p[0]];
        list.appendChild(el("div", { class: "nm" }, el("span", {}, [el("b", { text: p[1] }), el("span", { class: "small muted", text: " · " + p[2] })])));
        list.appendChild(el("div", { class: "fg", text: v == null ? "—" : fmt.num(v, 0) + "/100" }));
        list.appendChild(el("div", { class: "bar" }, el("i", { style: { width: (v || 0) + "%" } })));
      });
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Đứng ở đâu trong nhóm theo dõi" }), list,
        el("p", { class: "note", text: "Vị trí phần trăm so với " + data.rows.length + " mã trong rổ, tính từ số liệu quá khứ" + (row.fa_period ? " (báo cáo tài chính kỳ " + row.fa_period + ")" : "") +
          ". Đây là thống kê mô tả, không phải đánh giá triển vọng hay lời khuyên giao dịch." })]));
      return root;
    });
  };
})();
