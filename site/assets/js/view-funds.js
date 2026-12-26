// Trang Quỹ mở: bảng lọc/sắp xếp, so sánh tối đa 4 quỹ, trang chi tiết từng quỹ.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  var TYPE = { STOCK: "Cổ phiếu", BOND: "Trái phiếu", BALANCED: "Cân bằng", MMF: "Tiền tệ", OTHER: "Khác" };
  var picked = [];   // [{code, slot}] — màu gắn với quỹ từ lúc chọn, không đổi khi bỏ quỹ khác

  function slice(s, fromDay) {
    var i = 0; while (i < s.t.length && s.t[i] < fromDay) i++;
    return { t: s.t.slice(i), v: s.v.slice(i) };
  }
  function rebased(s, base) { var v0 = s.v[0]; return { t: s.t, v: s.v.map(function (x) { return x / v0 * (base || 100); }) }; }
  DT.sliceSeries = slice; DT.rebaseSeries = rebased;

  function compareFigure(rows, series) {
    var sel = picked.map(function (p) { return { p: p, row: rows.filter(function (r) { return r.code === p.code; })[0] }; }).filter(function (x) { return x.row && series[x.row.id]; });
    if (sel.length < 2) return el("p", { class: "note", text: "Tích chọn 2 đến 4 quỹ trong bảng để so sánh đường tăng trưởng." });
    var start = Math.max.apply(null, sel.map(function (x) { return series[x.row.id].t[0]; }));
    return DT.lineFigure({
      title: "So sánh " + sel.map(function (x) { return x.row.code; }).join(", "),
      sub: "Quy về 100 tại " + fmt.day(start) + ", ngày quỹ trẻ nhất trong nhóm bắt đầu có NAV",
      series: sel.map(function (x) { var s = rebased(slice(series[x.row.id], start)); return { name: x.row.code, color: x.p.slot, t: s.t, v: s.v }; }),
      yFmt: function (v) { return fmt.num(v, 0); }, tipFmt: function (v) { return fmt.num(v, 1); }, endLabels: true, refLine: 100, height: 340,
      table: function () {
        return { head: ["Quỹ", "1 năm", "3 năm/năm", "5 năm/năm", "Biến động 1 năm", "Sụt giảm sâu nhất"], rows: sel.map(function (x) {
          var r = x.row; return [r.code, fmt.pct(r.ret["1Y"]), fmt.pct(r.cagr["3Y"]), fmt.pct(r.cagr["5Y"]), fmt.pct(r.vol_1y, 1, false), fmt.pct(r.mdd, 1, false)];
        }) };
      }
    });
  }

  // Trung vị từng nhóm quỹ đặt cạnh VN-Index cùng kỳ
  function groupTable(g) {
    if (!g || !g.kinds || !g.kinds.length) return null;
    var pc = function (v) { return v == null ? "—" : DT.delta(v, 1, { arrow: false }); };
    var rows = g.kinds.map(function (k) {
      return ["Quỹ " + TYPE[k.type].toLowerCase() + " (" + k.n + ")", pc(k.ytd), pc(k.prev), pc(k.y3), k.beat == null || k.type === "BOND" || k.type === "MMF" ? "—" : k.beat + "/" + k.n, fmt.pct(k.lo, 1) + " đến " + fmt.pct(k.hi, 1)];
    });
    if (g.vn) rows.push(["VN-Index", pc(g.vn.ytd), pc(g.vn.prev), "—", "—", "—"]);
    return el("section", { class: "sec", id: "fund-groups" }, [el("h2", { text: "Nhóm quỹ nào đang ra sao" }),
      DT.plainTable({ head: ["Nhóm quỹ", "Từ đầu năm", "Năm trước", "3 năm, mỗi năm", "Hơn VN-Index", "Thấp nhất đến cao nhất, từ đầu năm"], rows: rows }),
      el("p", { class: "note", style: { "margin-top": "8px" }, text: "Mỗi ô là quỹ đứng giữa nhóm (trung vị). Chỉ gồm quỹ còn hoạt động, nên thường đẹp hơn thực tế của cả nhóm trong quá khứ. VN-Index chưa cộng cổ tức." })]);
  }
  function sellFees(det) {
    var f = (det.fees || []).filter(function (x) { return x.type === "SELL" && (x.unit === "MONTH" || x.unit === "DAY"); });
    if (!f.length) return null;
    var unit = function (x) { return x.unit === "DAY" ? " ngày" : " tháng"; }, seen = {};
    var rows = f.filter(function (x) { var k = x.unit + x.from + "-" + x.to; if (seen[k]) return false; seen[k] = 1; return true; }).map(function (x) {
      return [x.to == null ? "Từ " + fmt.num(x.from || 0) + unit(x) : !x.from ? "Dưới " + fmt.num(x.to) + unit(x) : fmt.num(x.from) + " đến dưới " + fmt.num(x.to) + unit(x), x.fee ? fmt.num(x.fee, 2) + "%" : "Miễn phí"];
    });
    return el("section", { class: "sec" }, [el("h2", { text: "Phí khi bán" }), DT.plainTable({ head: ["Thời gian nắm giữ", "Phí bán"], rows: rows }),
      el("p", { class: "note", style: { "margin-top": "8px" }, text: "Biểu phí theo Fmarket; mua qua nơi khác có thể khác. Phí này tách riêng với thuế 0,1% trên giá trị bán; nắm giữ từ 2 năm được miễn thuế từ 01/7/2026." })]);
  }

  DT.views.funds = function () {
    return DT.load("funds").then(function (data) {
      var root = el("section", { class: "view" });
      root.appendChild(el("header", {}, [
        el("h1", { text: "Quỹ mở tại Việt Nam" }),
        el("p", { class: "lede", text: data.rows.length ? data.rows.length + " quỹ, giá trị tài sản ròng (NAV) cập nhật đến " + fmt.date(data.asof) +
          ". Lợi nhuận đã trừ phí quản lý, chưa trừ phí mua bán và thuế. Quỹ mới thành lập có ít số liệu nên dễ trông đẹp hoặc xấu bất thường." : "" })
      ]));
      if (!data.rows.length) { root.appendChild(DT.emptyState("Chưa lấy được danh sách quỹ trong lượt cập nhật gần nhất.")); return root; }
      var gt = groupTable(data.groups); if (gt) root.appendChild(gt);
      var st = { type: "ALL", q: "", age: 0 };
      var types = [["ALL", "Tất cả"]].concat(Object.keys(data.counts).map(function (k) { return [k, (TYPE[k] || k) + " (" + data.counts[k] + ")"]; }));
      var compareBox = el("div", { id: "fund-compare" });
      function drawCompare() { DT.load("series_funds").then(function (s) { compareBox.replaceChildren(compareFigure(data.rows, s)); }); }
      function filtered() {
        var q = st.q.trim().toLowerCase();
        return data.rows.filter(function (r) {
          return (st.type === "ALL" || r.type === st.type) && r.age_years >= st.age &&
            (!q || (r.code + " " + r.name + " " + r.manager).toLowerCase().indexOf(q) >= 0);
        });
      }
      var table = DT.table({ rows: filtered(), sortKey: "ytd", cols: [
        { key: "code", label: "Quỹ", align: "l", val: function (r) { return r.code; }, cell: function (r) {
          return el("span", {}, [el("a", { class: "sym", href: "#quy-mo-" + r.code, text: r.code }), r.stale ? el("span", { class: "tag warn", text: "NAV cũ", style: { "margin-left": "6px" } }) : null,
            r.off ? el("span", { class: "tag warn", text: "Để trống", title: "NAV chưa cộng lợi nhuận đã chia, nên không tính được lợi nhuận từ NAV", style: { "margin-left": "6px" } }) : null,
            el("span", { class: "sub2", text: r.manager || r.name, title: r.name })]);
        } },
        { key: "ytd", label: "Từ đầu năm", val: function (r) { return r.ret.YTD; }, cell: function (r) { return DT.delta(r.ret.YTD, 1, { arrow: false }); } },
        { key: "pick", label: "So sánh", cell: function (r) {
          var on = picked.some(function (p) { return p.code === r.code; });
          return el("input", { type: "checkbox", "aria-label": "So sánh " + r.code, checked: on, onchange: function (e) {
            if (e.target.checked) {
              if (picked.length >= 4) { e.target.checked = false; return; }
              var used = picked.map(function (p) { return p.slot; }), slot = [1, 2, 3, 4].filter(function (s) { return used.indexOf(s) < 0; })[0];
              picked.push({ code: r.code, slot: slot });
            } else picked = picked.filter(function (p) { return p.code !== r.code; });
            drawCompare();
          } });
        } },
        { key: "r1", label: "1 năm", val: function (r) { return r.ret["1Y"]; }, cell: function (r) { return DT.delta(r.ret["1Y"], 1, { arrow: false }); } },
        { key: "c3", label: "3 năm/năm", title: "Lợi nhuận kép bình quân mỗi năm trong 3 năm", val: function (r) { return r.cagr["3Y"]; }, cell: function (r) { return DT.delta(r.cagr["3Y"], 1, { arrow: false }); } },
        { key: "c5", label: "5 năm/năm", val: function (r) { return r.cagr["5Y"]; }, cell: function (r) { return DT.delta(r.cagr["5Y"], 1, { arrow: false }); } },
        { key: "vol", label: "Biến động", title: "Độ lệch chuẩn lợi nhuận 1 năm gần nhất, quy năm", firstDir: "asc", val: function (r) { return r.vol_1y; }, cell: function (r) { return fmt.pct(r.vol_1y, 1, false); } },
        { key: "mdd", label: "Sụt giảm sâu nhất", firstDir: "asc", val: function (r) { return r.mdd; }, cell: function (r) { return fmt.pct(r.mdd, 1, false); } },
        { key: "sh", label: "Sharpe 3 năm", title: "Lợi nhuận vượt lãi suất tiền gửi trên mỗi đơn vị biến động", val: function (r) { return r.sharpe_3y; }, cell: function (r) { return fmt.num(r.sharpe_3y, 2); } },
        { key: "fee", label: "Phí quản lý", firstDir: "asc", val: function (r) { return r.mgmt_fee; }, cell: function (r) { return r.mgmt_fee == null ? "—" : fmt.num(r.mgmt_fee, 2) + "%"; } },
        { key: "type", label: "Loại", align: "l", val: function (r) { return TYPE[r.type] || r.type; } },
        { key: "age", label: "Tuổi (năm)", val: function (r) { return r.age_years; }, cell: function (r) { return fmt.num(r.age_years, 1); } }
      ] });
      var update = function () { table.update(filtered()); };
      var search = el("input", { id: "fund-q", type: "search", placeholder: "Mã quỹ, công ty quản lý", oninput: function () { st.q = search.value; update(); } });
      if (gt) root.appendChild(el("h2", { text: "Từng quỹ", style: { margin: "30px 0 12px" } }));
      root.appendChild(el("div", { class: "controls" }, [
        DT.chips(types, st.type, function (v) { st.type = v; update(); }, "Loại quỹ"),
        DT.field("Tìm quỹ", search),
        DT.field("Đã hoạt động ít nhất", DT.select("fund-age", [[0, "Không giới hạn"], [1, "1 năm"], [3, "3 năm"], [5, "5 năm"]], 0, function (v) { st.age = +v; update(); }))
      ]));
      root.appendChild(table);
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "So sánh quỹ" }), compareBox]));
      drawCompare();
      root.appendChild(el("p", { class: "note", style: { "margin-top": "16px" }, text: "Nguồn NAV: " + (data.source || "chưa rõ") + ". Thứ hạng trong bảng là thống kê quá khứ, không phải nhận định quỹ nào tốt hơn cho bạn." }));
      var aff = DT.affiliateBox("funds"); if (aff) root.appendChild(aff);
      return root;
    });
  };

  DT.views.fund = function (code) {
    return DT.loadAll(["funds", "series_funds", "series_indices"]).then(function (r) {
      var data = r[0], row = data.rows.filter(function (x) { return x.code === code; })[0];
      var root = el("section", { class: "view" });
      root.appendChild(el("p", { class: "small" }, el("a", { href: "#quy-mo", text: "‹ Bảng quỹ mở" })));
      if (!row) { root.appendChild(el("h1", { text: "Không có quỹ " + code })); root.appendChild(DT.emptyState("Mã quỹ này không có trong dữ liệu hiện tại.")); return root; }
      var full = r[1][row.id], det = data.details[row.id] || {}, vn = DT.joinSeries(r[2].VNINDEX);
      root.appendChild(el("header", {}, [el("h1", { text: row.code }), el("p", { class: "lede", text: row.name }),
        el("div", { class: "row", style: { "margin-top": "10px" } }, [el("span", { class: "tag", text: "Quỹ " + (TYPE[row.type] || row.type).toLowerCase() }),
          row.manager ? el("span", { class: "tag", text: row.manager }) : null, row.inception ? el("span", { class: "small muted", text: "Thành lập " + fmt.date(row.inception) }) : null])]));
      root.appendChild(el("div", { class: "tiles" }, [
        DT.tile("NAV/chứng chỉ quỹ · " + fmt.date(row.nav_date), fmt.num(row.nav, 2)),
        DT.tile("Từ đầu năm", fmt.pct(row.ret.YTD)), DT.tile("1 năm", fmt.pct(row.ret["1Y"])), DT.tile("3 năm, bình quân/năm", fmt.pct(row.cagr["3Y"])),
        DT.tile("5 năm, bình quân/năm", fmt.pct(row.cagr["5Y"])), DT.tile("Biến động 1 năm", fmt.pct(row.vol_1y, 1, false)),
        DT.tile("Sụt giảm sâu nhất", fmt.pct(row.mdd, 1, false), row.mdd_peak ? el("span", { class: "muted", text: fmt.date(row.mdd_peak) + " – " + fmt.date(row.mdd_trough) }) : null),
        DT.tile("Phí quản lý", row.mgmt_fee == null ? "—" : fmt.num(row.mgmt_fee, 2) + "%/năm")
      ]));

      if (row.off) root.appendChild(el("p", { class: "note", text: "Quỹ này có lợi nhuận tính từ NAV lệch với số Fmarket công bố, thường vì quỹ đã chia lợi nhuận cho nhà đầu tư và NAV giảm tương ứng. Trang để trống các chỉ số lợi nhuận và rủi ro thay vì hiện con số sai." }));
      var st = { range: "ALL", vs: false }, chartBox = el("div");
      function draw() {
        var lastDay = full.t[full.t.length - 1], from = st.range === "ALL" ? full.t[0] : lastDay - Math.round(+st.range * 365.25);
        var s = slice(full, from), series;
        if (st.vs && vn.t.length) {
          var start = Math.max(s.t[0], vn.t[0]);
          s = slice(s, start);
          var b = slice(vn, s.t[0]);
          series = [{ name: row.code, color: 1, t: s.t, v: rebased(s).v }, { name: "VN-Index", color: "muted", t: b.t, v: rebased(b).v }];
        } else series = [{ name: row.code, color: 1, t: s.t, v: s.v }];
        chartBox.replaceChildren(DT.lineFigure({
          title: st.vs ? row.code + " so với VN-Index" : "NAV mỗi chứng chỉ quỹ", sub: st.vs ? "Cả hai quy về 100 tại " + fmt.day(s.t[0]) + ", ngày sớm nhất có đủ hai chuỗi" : data.step === "month" ? "Đồng, số liệu cuối tháng, bốn năm gần nhất" : "Đồng, số liệu cuối tuần; cũ hơn 5 năm là cuối tháng",
          series: series, endLabels: st.vs, refLine: st.vs ? 100 : null,
          yFmt: function (v) { return fmt.num(v, 0); }, tipFmt: function (v) { return fmt.num(v, st.vs ? 1 : 2); },
          table: function () { return DT.monthlyTable(series, function (v) { return fmt.num(v, st.vs ? 1 : 2); }); }
        }));
      }
      draw();
      root.appendChild(el("section", { class: "sec" }, [
        el("div", { class: "controls" }, [DT.chips([["1", "1 năm"], ["3", "3 năm"], ["5", "5 năm"], ["ALL", "Toàn bộ"]], st.range, function (v) { st.range = v; draw(); }, "Khoảng thời gian"),
          !vn.t.length ? null : el("label", { class: "check" }, [el("input", { type: "checkbox", id: "fund-vs", onchange: function (e) { st.vs = e.target.checked; draw(); } }), "So với VN-Index"])]),
        chartBox]));

      var yrs = row.years || [];
      if (yrs.length > 1) {
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Từng năm" }), DT.barFigure({
          title: "Lợi nhuận theo năm dương lịch", sub: yrs.some(function (y) { return y.partial; }) ? "* Năm chưa trọn" : "",
          cats: yrs.map(function (y) { return y.year + (y.partial ? "*" : ""); }), groups: [{ name: row.code, values: yrs.map(function (y) { return y.ret; }) }],
          polarity: true, yFmt: function (v) { return fmt.pct(v, 0); }, height: 260,
          table: function () { return { head: ["Năm", "Lợi nhuận"], rows: yrs.map(function (y) { return [y.year + (y.partial ? "*" : ""), fmt.pct(y.ret)]; }) }; }
        })]));
      }
      if (row.roll_1y) {
        var ro = row.roll_1y;
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Nếu giữ đúng 1 năm, bất kể mua lúc nào" }),
          el("p", { class: "lede", text: "Trong " + fmt.num(ro.n) + " khoảng 1 năm đã qua của quỹ: " + fmt.pct(ro.pct_positive, 0, false) + " số khoảng có lãi." }),
          el("div", { class: "tiles", style: { "margin-top": "12px" } }, [DT.tile("Tệ nhất", fmt.pct(ro.min)), DT.tile("Một phần tư kém nhất dừng ở", fmt.pct(ro.p25)),
            DT.tile("Trung vị", fmt.pct(ro.median)), DT.tile("Một phần tư tốt nhất bắt đầu từ", fmt.pct(ro.p75)), DT.tile("Tốt nhất", fmt.pct(ro.max))])]));
      }
      if ((det.assets && det.assets.length) || (det.top && det.top.length)) {
        var sec = el("section", { class: "sec" }, el("h2", { text: "Quỹ đang nắm giữ gì" }));
        if (det.assets && det.assets.length) sec.appendChild(el("div", { class: "panel", style: { "margin-bottom": "14px" } }, [el("h3", { text: "Phân bổ tài sản", style: { "margin-bottom": "10px" } }),
          DT.segBar(det.assets.slice(0, 6).map(function (a) { return { name: a.name, value: a.pct }; }))]));
        if (det.top && det.top.length) sec.appendChild(DT.plainTable({ left: [1, 2], head: ["Khoản nắm giữ lớn nhất", "Loại", "Ngành", "Tỷ trọng"],
          rows: det.top.map(function (h) { return [h.code, h.kind, h.industry || "—", fmt.num(h.pct, 2) + "%"]; }) }));
        if (det.holdings_date) sec.appendChild(el("p", { class: "note", style: { "margin-top": "8px" }, text: "Danh mục theo công bố gần nhất của quỹ, ngày " + fmt.date(det.holdings_date) + "." }));
        root.appendChild(sec);
      }
      var sf = sellFees(det); if (sf) root.appendChild(sf);
      return root;
    });
  };
})();
