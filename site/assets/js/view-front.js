// Trang chủ của bản số thật. Thứ tự: toàn cảnh các kênh → nhận định và lịch → cổ phiếu → từng kênh → công cụ.
// Mỗi khối: tiêu đề là kết luận tính từ số liệu, một hình hợp với loại số đó, một đường dẫn sang trang chi tiết.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;

  function isoDay(iso) { return Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / DT.DAY; }
  function bn(x) { return fmt.num(x, 0) + " tỷ"; }
  function signedBn(x) { return x == null ? "—" : (x > 0 ? "mua ròng " : x < 0 ? "bán ròng " : "") + fmt.num(Math.abs(x), 0) + " tỷ"; }
  function dir(x) { return x > 0 ? "up" : x < 0 ? "down" : "muted"; }
  function go(href, text) { return el("p", { class: "fp-go" }, el("a", { href: "#" + href, text: text })); }
  function panel(id, title, kids, cls) { return el("section", { class: "fp-panel" + (cls ? " " + cls : ""), id: id }, [el("h3", { text: title })].concat(kids)); }
  function ytdOf(iso) { return "đến " + fmt.date(iso); }

  // ---- Mở đầu: mọi kênh trên cùng một thước đo ----
  function hero(h, board) {
    var y = h.ytd, kids = [el("div", { class: "hero-text" }, [
      el("h1", { text: "Toàn cảnh đầu tư Việt Nam, bằng số liệu thật" }),
      el("p", { class: "lede", text: y ? y.text : "Chỉ số chứng khoán, vàng, đô la, lãi suất và dòng tiền khối ngoại sau mỗi phiên. Mỗi con số đều ghi ngày và nguồn." }),
      el("div", { class: "hero-cta" }, [
        el("a", { class: "btn primary lg", href: DT.isHidden("groups") ? "#cong-cu" : "#so-sanh-kenh", text: DT.isHidden("groups") ? "Mở công cụ tính" : "So sánh các kênh" }),
        el("a", { class: "btn lg", href: "#theo-doi", text: "Đặt cảnh báo giá" })]),
      el("p", { class: "fp-trust", text: "Số liệu kiểm tra chéo trước khi đăng. Không quảng cáo, không theo dõi người xem, không khuyến nghị mua bán." })])];
    if (y) {
      var top = Math.max(0, y.rows[0].chg), low = Math.max(0, -y.rows[y.rows.length - 1].chg), span = top + low || 1, zero = low / span * 100;   // mốc 0 đặt theo số liệu để không bỏ trống một phía
      kids.push(el("figure", { class: "fp-ytd", id: "ytd" }, [
        el("figcaption", {}, [el("b", { text: "Thay đổi từ đầu năm " + y.year }), el("span", { text: "Bấm vào từng dòng để xem chi tiết" })]),
        el("ul", {}, y.rows.map(function (r) {
          var w = Math.max(Math.abs(r.chg) / span * 100, 0.8);
          return el("li", {}, el("a", { href: "#" + r.route, title: ytdOf(r.asof) + (r.note ? "; " + r.note : "") }, [
            el("span", { class: "nm", text: r.name }),
            el("span", { class: "tr", "aria-hidden": "true", style: { "background-position": zero + "% 0" } }, el("i", { class: r.chg < 0 ? "n" : "p", style: { width: w + "%", left: (r.chg < 0 ? zero - w : zero) + "%", right: "auto" } })),
            el("span", { class: "vl num", text: fmt.pct(r.chg, 1) })]));
        })),
        el("p", { class: "note", text: "Quỹ là mức của quỹ đứng giữa nhóm; tiết kiệm là lãi khi đáo hạn; căn hộ tính đến quý gần nhất có số; Bitcoin và vàng thế giới tính theo USD. Kết quả đã qua không báo trước tương lai." })]));
    } else if (board) kids.push(indexPanel(board));
    return el("header", { class: "hero front" }, kids);
  }

  // ---- Nhận định và lịch ----
  function reviewSection() {
    var w = (DT.meta && DT.meta.weekly) || [], ev = (DT.meta && DT.meta.events) || [];
    if (!w.length) return null;
    var lead = w[0], name = function (r) { return r.kind === "week" ? "Tuần " + r.span : r.span.replace(/ \(.*/, ""); };
    return el("section", { class: "sec fp-review", id: "weekly-card" }, [
      el("div", { class: "fp-lead" }, [el("h2", {}, el("a", { href: "#" + lead.route, text: lead.title })), el("p", { text: lead.summary }),
        el("ul", { class: "fp-terms" }, w.map(function (r) {
          return el("li", {}, el("a", { href: "#" + r.route }, [el("span", { text: name(r) }), DT.delta(r.chg, 1)]));
        }))]),
      ev.length ? el("div", { class: "fp-cal" }, [el("h3", { text: "Sắp diễn ra" }), el("ol", {}, ev.map(function (e) {
        return el("li", {}, [el("time", { datetime: e.date }, [el("b", { text: e.date.slice(8, 10) }), "Tháng " + +e.date.slice(5, 7)]), el("span", { text: e.title + (e.when ? ", " + e.when : "") })]);
      })), go("su-kien", "Toàn bộ lịch sự kiện")]) : null]);
  }

  // ---- Cổ phiếu ----
  function breadthBar(r) {
    var n = r.adv + r.dec + (r.unch || 0) || 1;
    function seg(v, cls, label) { return el("span", { class: "br-" + cls, style: { flex: v / n + " 1 0" }, title: label + ": " + v + " mã" }); }
    return el("div", {}, [
      el("div", { class: "breadth", role: "img", "aria-label": r.adv + " mã tăng, " + (r.unch || 0) + " mã đứng giá, " + r.dec + " mã giảm trên HOSE" },
        [seg(r.adv, "up", "Tăng"), seg(r.unch || 0, "ref", "Đứng giá"), seg(r.dec, "down", "Giảm")]),
      el("div", { class: "row small num", style: { "justify-content": "space-between", "margin-top": "6px" } }, [
        el("span", { class: "up", text: "▲ " + r.adv + " tăng" }), el("span", { class: "muted", text: (r.unch || 0) + " đứng giá" }), el("span", { class: "down", text: "▼ " + r.dec + " giảm" })])]);
  }

  // Bảng chỉ số và ba số của phiên; đổi theo giá trong phiên.
  function indexPanel(board) {
    var sess = board.sessions || [], live = board.live;
    var lastOf = function (k) { return sess.filter(function (r) { return r[k] != null; }).slice(-1)[0]; };
    var lv = lastOf("value"), lf = lastOf("foreign"), lb = lastOf("adv"), facts = [];
    var br = live && live.vn && live.vn.adv != null ? live.vn : lb;
    if (br) facts.push(el("div", { class: "fp-breadth" }, [el("div", { class: "lab", text: "Độ rộng HOSE" }), breadthBar(br)]));
    if (lv) {
      var a = sess.filter(function (r) { return r.value != null; }), avg = a.reduce(function (s, r) { return s + r.value; }, 0) / a.length, now = live && live.vn && live.vn.value;
      facts.push(el("div", {}, [el("div", { class: "lab", text: "Khớp lệnh HOSE" }), el("b", { class: "num", text: bn(now || lv.value) }),
        el("span", { class: "muted small", text: now ? "đang trong phiên" : fmt.pct(lv.value / avg - 1, 0) + " so với bình quân " + a.length + " phiên" })]));
    }
    if (lf) facts.push(el("div", {}, [el("div", { class: "lab", text: "Khối ngoại ngày " + fmt.date(lf.date).slice(0, 5) }), el("b", { class: "num " + dir(lf.foreign), text: (lf.foreign > 0 ? "+" : lf.foreign < 0 ? "−" : "") + bn(Math.abs(lf.foreign)) }),
      el("span", { class: "muted small", text: lf.foreign > 0 ? "mua ròng" : lf.foreign < 0 ? "bán ròng" : "cân bằng" })]));
    return el("div", { class: "fp-index", id: "session-today" }, [
      el("div", { class: "lab", text: live ? DT.liveNote(live) : "Đóng cửa " + fmt.date(board.asof) }),
      el("table", {}, el("tbody", {}, board.indices.map(function (ix) {
        return el("tr", { "data-index": ix.key }, [el("th", { scope: "row", text: ix.name }), el("td", { class: "num", text: fmt.num(ix.last, 2) }), el("td", {}, DT.delta(ix.chg_1d, 2))]);
      }))), el("div", { class: "fp-facts" }, facts)]);
  }

  function vnFigure(h, board) {
    var sess = board.sessions || [], s = h.vnindex || { t: sess.map(function (r) { return isoDay(r.date); }), v: sess.map(function (r) { return r.vnindex; }) };
    if (s.t.length < 3) return null;
    var box = el("div"), RANGES = [["22", "1 tháng"], ["125", "6 tháng"], ["250", "1 năm"], ["0", "Từ đầu 2025"]], cur = h.vnindex ? "250" : "0";
    function draw() {
      var n = +cur, t = n ? s.t.slice(-n) : s.t, v = n ? s.v.slice(-n) : s.v, chg = v[v.length - 1] / v[0] - 1;
      box.replaceChildren(DT.lineFigure({ title: "VN-Index " + (chg < 0 ? "giảm " : "tăng ") + fmt.pct(Math.abs(chg), 1).replace("+", "") + (h.vnindex ? (n ? " trong " : " ") + RANGES.filter(function (r) { return r[0] === cur; })[0][1].toLowerCase() : " qua " + t.length + " phiên"), sub: "Điểm đóng cửa, " + fmt.day(t[0]) + " đến " + fmt.day(t[t.length - 1]),
        height: 290, area: true, series: [{ name: "VN-Index", color: 1, t: t, v: v }], yFmt: function (x) { return fmt.num(x, 0); }, tipFmt: function (x) { return fmt.num(x, 2); },
        table: function () { return { head: ["Phiên", "VN-Index"], rows: t.map(function (d, i) { return [fmt.day(d), fmt.num(v[i], 2)]; }).reverse().slice(0, 60) }; } }));
    }
    draw();
    return el("div", {}, [h.vnindex ? DT.chips(RANGES, cur, function (v) { cur = v; draw(); }, "Khoảng thời gian") : null, box]);
  }

  function foreignPanel(h, board) {
    var f = h.foreign, det = (board.sessions || []).filter(function (r) { return r.foreign != null; });
    if (!f && det.length < 2) return null;
    var cats = f ? f.rows.map(function (r) { return +r.m.slice(5) + "/" + r.m.slice(2, 4); }) : det.map(function (r) { return r.date.slice(8, 10) + "/" + r.date.slice(5, 7); });
    var vals = f ? f.rows.map(function (r) { return r.v / 1000; }) : det.map(function (r) { return r.foreign; });
    return panel("foreign", f ? f.title : "Khối ngoại từng phiên", [
      DT.barFigure({ title: "Giá trị ròng trên HOSE", sub: f ? "Nghìn tỷ đồng mỗi tháng; dưới 0 là bán ròng" : "Tỷ đồng mỗi phiên; dưới 0 là bán ròng", height: 220, polarity: true, labels: !f, cats: cats, groups: [{ name: "Khối ngoại", values: vals }],
        yFmt: function (x) { return fmt.num(x, f && Math.abs(x) < 10 && x % 1 ? 1 : 0); } }), f ? el("p", { class: "note", text: f.text }) : null]);
  }

  function sectorPanel(st) {
    if (!st || !st.sectors) return null;
    var max = Math.max.apply(null, st.sectors.map(function (s) { return Math.abs(s.chg); })) || 1;
    return panel("sectors", st.sec_title, [el("p", { class: "sub", text: "Mức thay đổi trung vị phiên " + fmt.date(st.asof) + (st.sectors.length === 10 ? ", năm nhóm đầu và năm nhóm cuối" : "") }),
      el("ul", { class: "fp-div" }, st.sectors.map(function (s) {
        return el("li", {}, [el("span", { class: "nm", text: s.name, title: s.name }), el("span", { class: "tr", "aria-hidden": "true" }, el("i", { class: s.chg < 0 ? "n" : "p", style: { width: Math.max(Math.abs(s.chg) / max * 50, 0.8) + "%" } })), el("span", { class: "vl num", text: fmt.pct(s.chg, 1) })]);
      })), go("co-phieu-ban-do", "Bản đồ nhiệt " + st.n + " mã")]);
  }

  function moversPanel(st) {
    if (!st || !st.up.length && !st.down.length) return null;
    function list(rows, head) {
      return el("div", {}, [el("div", { class: "lab", text: head }), el("ul", { class: "fp-mv" }, rows.map(function (r) {
        return el("li", {}, el("a", { href: "#co-phieu-" + r.symbol }, [el("b", { text: r.symbol }), el("span", { class: "num muted", text: fmt.num(r.price / 1000, 2) }), DT.delta(r.chg, 1, { arrow: false })]));
      }))]);
    }
    return panel("movers", "Biến động mạnh nhất phiên", [el("p", { class: "sub", text: "Giá nghìn đồng, phiên " + fmt.date(st.asof) + "; chỉ mã giao dịch từ 5 tỷ đồng mỗi phiên" }),
      el("div", { class: "fp-two" }, [list(st.up, "Tăng"), list(st.down, "Giảm")]), go("co-phieu", "Lọc toàn bộ cổ phiếu")]);
  }

  function sessionTable(board) {
    var det = (board.sessions || []).filter(function (r) { return r.foreign != null; }), n2 = function (x) { return x == null ? "—" : fmt.num(x, 2); };
    if (!det.length) return null;
    return el("details", { class: "fp-more" }, [el("summary", { text: "Bảng " + det.length + " phiên gần nhất" }),
      DT.plainTable({ head: ["Phiên", "VN-Index", "Thay đổi", "VN30", "HNX", "UPCoM", "Khớp lệnh HOSE", "Khối ngoại", "Tăng / giảm"],
        rows: det.slice().reverse().map(function (r) {
          return [fmt.date(r.date), fmt.num(r.vnindex, 2), r.chg == null ? "—" : DT.delta(r.chg, 2), n2(r.vn30), n2(r.hnx), n2(r.upcom), r.value == null ? "—" : bn(r.value),
            el("span", { class: dir(r.foreign), text: signedBn(r.foreign) }), r.adv == null ? "—" : r.adv + " / " + r.dec];
        }) }),
      el("div", { class: "row", style: { "margin-top": "10px" } }, el("button", { type: "button", class: "btn", id: "csv-sessions", onclick: function () { DT.proGate("Tải số liệu về máy (CSV)"); } }, ["Tải CSV ", el("span", { class: "tag", text: "Pro" })])),
      el("p", { class: "note", text: "Giá trị khớp lệnh không gồm giao dịch thỏa thuận." })]);
  }

  function stockSection(h, market, live) {
    var board = market.board, side = indexPanel((live || market).board || board);
    DT.liveListeners.push(function () { var x = indexPanel((DT.market && DT.market.board) || board); side.replaceWith(x); side = x; });
    var three = [foreignPanel(h, board), sectorPanel(h.stocks), moversPanel(h.stocks)].filter(Boolean);
    return el("section", { class: "sec", id: "sessions" }, [el("h2", { text: "Cổ phiếu" }),
      el("div", { class: "fp-main" }, [vnFigure(h, board), h.ytd ? side : null]), three.length ? el("div", { class: "fp-three n" + three.length }, three) : null, sessionTable(board)]);
  }

  // ---- Các kênh khác ----
  // Mỗi chấm một quỹ, đặt theo lợi nhuận từ đầu năm; vạch đứng là VN-Index.
  function fundPanel(f) {
    if (!f) return null;
    var all = f.vn, lo = all, hi = all;
    f.lanes.forEach(function (l) { l.dots.forEach(function (d) { lo = Math.min(lo, d[1]); hi = Math.max(hi, d[1]); }); });
    lo = Math.min(lo, 0); hi = Math.max(hi, 0);
    var pad = (hi - lo) * 0.05, x = function (v) { return (v - lo + pad) / (hi - lo + 2 * pad) * 100 + "%"; };
    return panel("fund-strip", f.title, [el("p", { class: "sub", text: "Mỗi chấm là một quỹ, từ đầu năm đến " + fmt.date(f.asof) + "; vạch đậm là quỹ đứng giữa nhóm" }),
      el("div", { class: "fp-strip" }, [
        el("div", { class: "axis" }, [el("i", { class: "zero", style: { left: x(0) } }), el("i", { class: "vn", style: { left: x(f.vn) } })])
      ].concat(f.lanes.map(function (l) {
          return el("div", { class: "lane", role: "img", "aria-label": "Quỹ " + l.name.toLowerCase() + ": " + l.dots.length + " quỹ, đứng giữa " + fmt.pct(l.mid, 1) }, [el("span", { class: "nm", text: l.name + " " }),
            el("div", { class: "pts" }, l.dots.map(function (d, i) { return el("i", { style: { left: x(d[1]), top: 28 + (i * 37 % 45) + "%" }, title: d[0] + ": " + fmt.pct(d[1], 1) }); }).concat(el("b", { style: { left: x(l.mid) } }))),
            el("span", { class: "vl num", text: fmt.pct(l.mid, 1) })]);
        }), [el("div", { class: "keys small" }, [el("span", { class: "vn", text: "VN-Index " + fmt.pct(f.vn, 1) }), el("span", { class: "zero", text: "Mốc 0%" })])])),
      go("quy-mo", "Bảng quỹ mở, biểu đồ từng quỹ")]);
  }

  function ratePanel(r) {
    if (!r) return null;
    var max = Math.max.apply(null, r.bins.map(function (b) { return b.n; }));
    return panel("rate-hist", r.title, [el("p", { class: "sub", text: "Gửi trực tuyến 12 tháng, " + r.n + " ngân hàng, ngày " + fmt.date(r.date) + "; cột là số ngân hàng" }),
      el("div", { class: "fp-hist", role: "img", "aria-label": r.bins.map(function (b) { return b.n + " ngân hàng từ " + fmt.num(b.lo, 1) + "%"; }).join(", ") }, r.bins.map(function (b) {
        return el("div", {}, [el("b", { class: "num", text: b.n || "" }), el("i", { style: { height: b.n / max * 112 + "px" } }), el("span", { class: "num", text: fmt.num(b.lo, 1) + "%" })]);
      })), el("p", { class: "note", text: r.text + " Mỗi cột rộng 0,5 điểm phần trăm, nhãn là mức thấp nhất của cột." }), go("tiet-kiem", "Lãi suất từng ngân hàng")]);
  }

  function goldPanel(board) {
    var g = board.spot && board.spot.gold, w = board.spot && board.spot.gold_world;
    if (!g || !w || !w.vnd_luong) return null;
    var tr = function (x) { return fmt.num(x / 1e6, 1) + " triệu/lượng"; }, base = w.vnd_luong / g.sell * 100, over = w.premium > 0;
    return panel("gold", "Vàng SJC " + (over ? "cao" : "thấp") + " hơn thế giới " + fmt.num(Math.abs(w.premium) / w.vnd_luong * 100, 0) + "%", [
      el("p", { class: "sub", text: "Giá bán ra ngày " + fmt.date(g.date) + " so với giá thế giới quy đổi" }),
      el("dl", { class: "fp-gold" }, [
        el("div", {}, [el("dt", { text: "SJC bán ra" }), el("dd", { class: "bar" }, el("i", { class: "sjc", style: { width: Math.min(100, 1e4 / base) + "%" } })), el("dd", { class: "num", text: tr(g.sell) })]),
        el("div", {}, [el("dt", { text: "Thế giới quy đổi" }), el("dd", { class: "bar" }, el("i", { style: { width: Math.min(100, base) + "%" } })), el("dd", { class: "num", text: tr(w.vnd_luong) })]),
        el("div", { class: "gap" }, [el("dt", { text: "Chênh lệch" }), el("dd", { class: "bar" }, over ? el("i", { class: "g", style: { width: 100 - base + "%", "margin-left": base + "%" } }) : null), el("dd", { class: "num", text: tr(Math.abs(w.premium)) })])]),
      el("p", { class: "note", text: "Mua vào " + fmt.num(g.buy / 1e6, 1) + " triệu. Thế giới " + fmt.num(w.usd_oz, 0) + " USD/ounce, đổi theo giá bán USD " + fmt.num(board.spot.usd.sell, 0) + " ₫, chưa gồm thuế và phí gia công nên chênh lệch thực tế thấp hơn." })]);
  }

  function cryptoPanel(c) {
    if (!c) return null;
    var body = el("tbody"), px = function (x) { return x >= 1 ? fmt.num(x, x >= 1000 ? 0 : 2) : x.toFixed(4).replace(".", ","); };
    function draw() {
      DT.fill(body, c.rows.map(function (r) {
        var l = DT.cryptoLive && DT.cryptoLive.px[r.symbol];
        return el("tr", {}, [el("th", { scope: "row", text: r.name }), el("td", { class: "num", text: px(l ? l[0] : r.price) }), el("td", {}, DT.delta(l ? l[1] : r.d1, 1, { arrow: false })), el("td", {}, DT.delta(r.ytd, 0, { arrow: false }))]);
      }));
    }
    draw(); if (DT.cryptoListeners) DT.cryptoListeners.push(draw);
    return panel("crypto-card", c.title, [DT.lineFigure({ title: "Bitcoin một năm qua", sub: "USD, giá chốt ngày đến " + fmt.date(c.asof), height: 180, area: true, series: [{ name: "Bitcoin", color: 2, t: c.v.map(function (_, i) { return c.start + i; }), v: c.v }], yFmt: function (x) { return fmt.num(x, 0); } }),
      el("table", { class: "fp-tbl" }, [el("thead", {}, el("tr", {}, ["Đồng", "USD", "1 ngày", "Từ đầu năm"].map(function (t) { return el("th", { scope: "col", text: t }); }))), body]),
      el("p", { class: "note", text: c.text + " Việt Nam xem crypto là tài sản rủi ro cao, có thể mất toàn bộ vốn." }), go("crypto", "Thị trường crypto và pháp lý")]);
  }

  function realtyPanel(r) {
    if (!r) return null;
    var max = Math.max.apply(null, r.deals.map(function (d) { return d.v; }));
    return panel("realty-card", r.title, [el("p", { class: "sub", text: "Số giao dịch thành công cả nước theo quý" }),
      el("div", { class: "fp-hist wide", role: "img", "aria-label": r.deals.map(function (d) { return "quý " + d.p + ": " + fmt.num(d.v, 0); }).join(", ") }, r.deals.map(function (d, i) {
        return el("div", {}, [el("b", { class: "num", text: fmt.num(d.v, 0) }), el("i", { class: i === r.deals.length - 1 ? "" : "dim", style: { height: d.v / max * 104 + "px" } }), el("span", { text: d.p })]);
      })),
      el("table", { class: "fp-tbl" }, [el("thead", {}, el("tr", {}, ["Căn hộ", "Triệu/m²", "So quý trước", "So cùng kỳ"].map(function (t) { return el("th", { scope: "col", text: t }); }))),
        el("tbody", {}, r.prices.map(function (p) { return el("tr", {}, [el("th", { scope: "row", text: p.name.replace("Căn hộ ", "") }), el("td", { class: "num", text: fmt.num(p.price, 0) }), el("td", {}, DT.delta(p.q / 100, 1, { arrow: false })), el("td", {}, DT.delta(p.y / 100, 0, { arrow: false }))]); }))]),
      go("bat-dong-san", "Báo cáo bất động sản " + r.period.charAt(0).toLowerCase() + r.period.slice(1))]);
  }

  var SWING = { "Rất thấp": 1, "Thấp": 2, "Trung bình": 3, "Cao": 4, "Rất cao": 5 };
  function groupPanel() {
    var m = DT.meta && DT.meta.groups;
    if (!m) return null;
    return panel("groups-card", "Chọn kênh theo mức dao động", [el("p", { class: "sub", text: "Càng nhiều vạch, giá trị khoản tiền càng dao động mạnh" }),
      el("ul", { class: "fp-groups" }, m.filter(function (x) { return !x.need || !DT.isHidden(x.need); }).map(function (x) {
        var k = Object.keys(SWING).filter(function (s) { return x.swing.indexOf(s) === 0; }).sort(function (a, b) { return b.length - a.length; })[0], n = SWING[k] || 3;
        return el("li", {}, el("a", { href: "#" + x.slug }, [el("b", { text: x.name }), el("span", { class: "lv", role: "img", "aria-label": "Dao động " + x.swing.toLowerCase(), title: x.swing }, [1, 2, 3, 4, 5].map(function (i) { return el("i", { class: i <= n ? "on" : "" }); }))]));
      })), go("so-sanh-kenh", "Chấm điểm 12 kênh theo ưu tiên của bạn")]);
  }

  // ---- Công cụ theo câu hỏi ----
  var TASKS = [["Kênh nào hợp với tôi?", "Đặt mức ưu tiên về an toàn, thanh khoản, thời gian nắm giữ để xếp hạng các kênh.", "so-sanh-kenh", "So sánh nhiều kênh", "groups"],
    ["Tiền của tôi đang nằm ở đâu?", "Ghi từng khoản đang giữ và khoản nợ để thấy tỷ trọng, lãi lỗ, tài sản ròng.", "danh-muc", "Mở sổ danh mục"],
    ["Mỗi tháng cần góp bao nhiêu?", "Tính lãi kép, số tiền cần góp cho mục tiêu, phí và thuế khi mua bán.", "cong-cu", "Mở công cụ tính"],
    ["Khi nào giá chạm mức tôi đợi?", "Ghim chỉ số, cổ phiếu, vàng, đô la và đặt ngưỡng để chuông báo.", "theo-doi", "Đặt cảnh báo"]];
  function taskSection() {
    return el("section", { class: "sec", id: "features" }, [el("h2", { text: "Dùng số liệu cho quyết định của bạn" }), el("ul", { class: "fp-tasks" }, TASKS.filter(function (t) { return !t[4] || !DT.isHidden(t[4]); }).map(function (t) {
      return el("li", {}, [el("h3", { text: t[0] }), el("p", { text: t[1] }), go(t[2], t[3])]);
    }))]);
  }

  DT.frontPage = function (market) {
    return DT.load("home").then(function (h) {
      var root = el("section", { class: "view front-page" }), board = market.board;
      var others = [fundPanel(h.funds), ratePanel(h.rates), cryptoPanel(h.crypto), realtyPanel(h.realty), board && board.real ? goldPanel(board) : null, groupPanel()].filter(Boolean);
      DT.fill(root, [hero(h, board), reviewSection(), board && board.real ? stockSection(h, market, DT.market) : null,
        others.length ? el("section", { class: "sec", id: "channels" }, [el("h2", { text: "Quỹ, tiết kiệm, crypto, nhà đất và vàng" }), el("div", { class: "fp-grid" }, others)]) : null, taskSection()]);
      return root;
    });
  };
})();
