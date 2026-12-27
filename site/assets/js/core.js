// Lõi ứng dụng: không gian tên DT, định dạng số kiểu Việt Nam, dựng DOM an toàn, tải dữ liệu, bảng sắp xếp được.
(function () {
  "use strict";
  var DT = window.DT = { views: {}, F: window.DTFinance, DAY: 86400000, themeListeners: [] };
  var cache = {};

  // ---- DOM --------------------------------------------------------------
  // el("div", {class: "x", text: "…", onclick: fn}, [con…]) — văn bản luôn đi qua textContent.
  DT.el = function (tag, attrs, kids) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (v == null || v === false) return;
      if (k === "text") node.textContent = v;
      else if (k === "html") node.innerHTML = v;            // chỉ dùng cho nội dung do chính website soạn
      else if (k === "style" && typeof v === "object") Object.keys(v).forEach(function (s) { node.style.setProperty(s, v[s]); });
      else if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    });
    (Array.isArray(kids) ? kids : kids == null ? [] : [kids]).forEach(function (c) {
      if (c == null || c === false) return;
      node.appendChild(typeof c === "object" ? c : document.createTextNode(String(c)));
    });
    return node;
  };
  var el = DT.el;
  // Thay toàn bộ con của một nút, bỏ qua phần tử rỗng (null/false).
  DT.fill = function (node, kids) {
    node.replaceChildren.apply(node, (kids || []).filter(function (k) { return k != null && k !== false; }));
    return node;
  };

  // ---- Định dạng ----------------------------------------------------------
  function nf(d) { return new Intl.NumberFormat("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d }); }
  var NF = [nf(0), nf(1), nf(2), nf(3)];
  var bad = function (x) { return x == null || !isFinite(x); };
  DT.fmt = {
    num: function (x, d) { return bad(x) ? "—" : NF[d || 0].format(x); },
    pct: function (x, d, signed) {
      if (bad(x)) return "—";
      var dd = d == null ? 1 : d, mag = Math.abs(x) * 100, s = NF[dd].format(mag) + "%";
      if (+mag.toFixed(dd) === 0) return s;                      // làm tròn về 0 thì không mang dấu ("0%" thay vì "−0%")
      if (signed === false) return (x < 0 ? "−" : "") + s;
      return (x > 0 ? "+" : "−") + s;
    },
    // Tiền gọn: 1,25 tỷ · 350 triệu · 12.500 ₫
    money: function (x) {
      if (bad(x)) return "—";
      var a = Math.abs(x), sign = x < 0 ? "−" : "";
      if (a >= 1e9) return sign + NF[a >= 1e11 ? 0 : 2].format(a / 1e9) + " tỷ";
      if (a >= 1e6) return sign + NF[a >= 1e8 ? 0 : 1].format(a / 1e6) + " triệu";
      return sign + NF[0].format(a) + " ₫";
    },
    vnd: function (x) { return bad(x) ? "—" : (x < 0 ? "−" : "") + NF[0].format(Math.abs(x)) + " ₫"; },
    mult: function (x) { return bad(x) ? "—" : NF[2].format(x) + " lần"; },
    date: function (iso) { return iso ? iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(0, 4) : "—"; },
    dayIso: function (n) { return new Date(n * DT.DAY).toISOString().slice(0, 10); },
    day: function (n) { return DT.fmt.date(DT.fmt.dayIso(n)); }
  };
  var fmt = DT.fmt;

  // Biến động có dấu + mũi tên, không dựa riêng vào màu.
  DT.delta = function (x, d, opts) {
    if (bad(x)) return el("span", { class: "muted", text: "—" });
    if (+(Math.abs(x) * 100).toFixed(d == null ? 1 : d) === 0) return el("span", { class: "num muted", text: fmt.pct(x, d) });   // làm tròn về 0: không tô màu, không mũi tên
    var arrow = (opts && opts.arrow === false) ? "" : (x > 0 ? "▲ " : x < 0 ? "▼ " : "");
    return el("span", { class: "num " + (x > 0 ? "up" : x < 0 ? "down" : "muted"), text: arrow + fmt.pct(x, d) });
  };

  // ---- Dữ liệu ------------------------------------------------------------
  DT.load = function (name) {
    if (!cache[name]) {
      var url = "data/" + name + ".json";                    // đường dẫn tương đối, không tham số: chạy được cả trên Pages lẫn trong Artifact
      cache[name] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error("Không tải được " + name + " (HTTP " + r.status + ")");
        return r.json();
      }).catch(function (e) { delete cache[name]; throw e; });
    }
    return cache[name];
  };
  DT.loadAll = function (names) { return Promise.all(names.map(DT.load)); };

  // Ghép phần tuần + phần ngày của một chuỗi {w:{t,v}, d:{t,v}} thành {t, v}.
  DT.joinSeries = function (s) {
    if (!s) return { t: [], v: [] };
    if (s.t) return s;
    return { t: s.w.t.concat(s.d.t), v: s.w.v.concat(s.d.v) };
  };

  // ---- Màu theo chủ đề ------------------------------------------------------
  DT.tokens = function () {
    var cs = getComputedStyle(document.documentElement), o = {};
    ["surface", "ink", "ink-2", "line", "line-2", "accent", "pos", "neg", "mid", "muted-series", "plane",
      "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"].forEach(function (k) { o[k] = cs.getPropertyValue("--" + k).trim(); });
    return o;
  };
  DT.slot = function (i) { return "var(--s" + (((i - 1) % 8) + 1) + ")"; };

  // ---- Tương phản: chọn chữ tối hay sáng cho một nền bất kỳ (luôn đạt ≥ 4,5:1 với một trong hai) ----
  function rgbOf(color) {
    var c = String(color).trim(), m;
    if ((m = /^#([0-9a-f]{3})$/i.exec(c))) c = "#" + m[1].replace(/./g, "$&$&");
    if ((m = /^#([0-9a-f]{6})$/i.exec(c))) return [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16)];
    if ((m = /^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(c))) return [+m[1], +m[2], +m[3]];
    return [128, 128, 128];
  }
  function lum(rgb) {
    var f = function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2]);
  }
  DT.mix = function (a, b, share) {                                  // trộn sRGB: share phần a, còn lại b
    var x = rgbOf(a), y = rgbOf(b);
    return [0, 1, 2].map(function (i) { return Math.round(x[i] * share + y[i] * (1 - share)); });
  };
  DT.css = function (rgb) { return "rgb(" + rgb.join(", ") + ")"; };
  DT.inkOn = function (bg) {
    var L = lum(Array.isArray(bg) ? bg : rgbOf(bg));
    return (L + 0.05) / 0.05 >= 1.05 / (L + 0.05) ? "#000000" : "#ffffff";   // đen/trắng thuần: luôn có một bên ≥ 4,58:1
  };
  function fireTheme() { DT.themeListeners.forEach(function (fn) { try { fn(); } catch (e) { /* bỏ qua */ } }); }
  if (window.matchMedia) window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", fireTheme);
  new MutationObserver(fireTheme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "data-season", "data-weather"] });

  // ---- Bảng sắp xếp được ----------------------------------------------------
  // cols: [{key, label, align: "l", val: fn(row) → giá trị để sắp, cell: fn(row) → Node | chuỗi, title}]
  DT.table = function (o) {
    var state = { key: o.sortKey || null, dir: o.sortDir || "desc" };
    var wrap = el("div", { class: "boxed" + (o.cls ? " " + o.cls : ""), tabindex: "0", role: "group", "aria-label": (o.label || "Bảng số liệu") + ", cuộn được bằng bàn phím" });
    var table = el("table", { class: "tbl" });
    var thead = el("thead"), tbody = el("tbody");
    table.appendChild(thead); table.appendChild(tbody); wrap.appendChild(table);
    if (o.caption) table.insertBefore(el("caption", { class: "small muted", text: o.caption, style: { "text-align": "left", padding: "8px 10px" } }), thead);

    function sorted() {
      var rows = o.rows.slice(), col = o.cols.filter(function (c) { return c.key === state.key; })[0];
      if (!col || !col.val) return rows;
      var sgn = state.dir === "asc" ? 1 : -1;
      return rows.sort(function (a, b) {
        var x = col.val(a), y = col.val(b), nx = x == null || x !== x, ny = y == null || y !== y;
        if (nx || ny) return nx && ny ? 0 : nx ? 1 : -1;          // thiếu số liệu luôn xuống cuối
        return typeof x === "string" ? sgn * x.localeCompare(y, "vi") : sgn * (x - y);
      });
    }
    function draw() {
      thead.replaceChildren(el("tr", {}, o.cols.map(function (c) {
        var th = el("th", { class: c.align === "l" ? "l" : "", scope: "col", title: c.title });
        if (!c.val) { th.textContent = c.label; return th; }
        th.setAttribute("aria-sort", state.key === c.key ? (state.dir === "asc" ? "ascending" : "descending") : "none");
        th.appendChild(el("button", {
          type: "button", text: c.label,
          onclick: function () {
            if (state.key === c.key) state.dir = state.dir === "asc" ? "desc" : "asc";
            else { state.key = c.key; state.dir = c.firstDir || (c.align === "l" ? "asc" : "desc"); }
            draw();
          }
        }));
        return th;
      })));
      var rows = sorted();
      if (!rows.length) {
        tbody.replaceChildren(el("tr", {}, el("td", { class: "l muted", colspan: o.cols.length, text: o.empty || "Không có dòng nào khớp bộ lọc." })));
        return;
      }
      tbody.replaceChildren.apply(tbody, rows.map(function (r) {
        return el("tr", {}, o.cols.map(function (c) {
          var v = c.cell ? c.cell(r) : c.val(r);
          return el("td", { class: (c.align === "l" ? "l " : "") + (c.cls || "") }, v);
        }));
      }));
    }
    draw();
    var outer = el("div", {}, [wrap, el("p", { class: "small muted scrollhint", hidden: true, text: "Kéo ngang bảng để xem thêm cột." })]);
    function hint() { outer.lastChild.hidden = wrap.scrollWidth <= wrap.clientWidth + 4; }
    requestAnimationFrame(hint);
    if (window.ResizeObserver) new ResizeObserver(hint).observe(wrap);
    outer.update = function (rows) { o.rows = rows; draw(); hint(); };
    return outer;
  };

  // Bảng tĩnh nhỏ từ {head: [..], rows: [[..]]} — dùng cho "Xem bảng số liệu" của biểu đồ.
  DT.plainTable = function (t) {
    var left = function (i) { return t.text || i === 0 || (t.left && t.left.indexOf(i) >= 0) ? "l" : ""; };
    return el("div", { class: "tablewrap", tabindex: "0", role: "group", "aria-label": "Bảng số liệu, cuộn được bằng bàn phím" }, el("table", { class: "tbl" + (t.text ? " text" : "") }, [
      el("thead", {}, el("tr", {}, t.head.map(function (h, i) { return el("th", { class: left(i), scope: "col", text: h }); }))),
      el("tbody", {}, t.rows.map(function (r) {
        return el("tr", {}, r.map(function (c, i) { return el("td", { class: left(i) }, c); }));
      }))
    ]));
  };

  // ---- Thành phần nhỏ -------------------------------------------------------
  DT.tile = function (label, value, extra) {
    return el("div", { class: "tile" }, [el("div", { class: "lab", text: label }), el("div", { class: "val", text: value }),
      extra ? el("div", { class: "dl" }, extra) : null]);
  };
  // Đường xu hướng nhỏ: nét 2px, vùng tô nhạt, chấm cuối.
  DT.spark = function (values, colorVar) {
    var w = 160, h = 34, n = values.length, ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 " + w + " " + h); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
    if (n < 2) return svg;
    var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values), span = hi - lo || 1;
    var pts = values.map(function (v, i) { return [(i / (n - 1)) * (w - 6) + 1, h - 4 - ((v - lo) / span) * (h - 8)]; });
    var d = pts.map(function (p, i) { return (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join("");
    var c = colorVar || "var(--s1)";
    function add(tag, a) { var e = document.createElementNS(ns, tag); Object.keys(a).forEach(function (k) { e.setAttribute(k, a[k]); }); svg.appendChild(e); }
    add("path", { d: d + "L" + pts[n - 1][0].toFixed(1) + " " + h + "L1 " + h + "Z", fill: c, opacity: "0.10" });
    add("path", { d: d, fill: "none", stroke: c, "stroke-width": "2", "stroke-linejoin": "round", "stroke-linecap": "round", "vector-effect": "non-scaling-stroke" });
    add("circle", { cx: pts[n - 1][0].toFixed(1), cy: pts[n - 1][1].toFixed(1), r: "3", fill: c, stroke: "var(--surface)", "stroke-width": "1.5" });
    return svg;
  };
  // Thước vị trí trong biên độ (0–1), có nhãn hai đầu.
  DT.range = function (pos, loLabel, hiLabel) {
    var p = Math.max(0, Math.min(1, pos || 0)) * 100;
    return el("div", {}, [
      el("div", { class: "rng", role: "img", "aria-label": "Vị trí " + Math.round(p) + "% trong biên độ" }, el("i", { style: { left: p + "%" } })),
      el("div", { class: "row small muted num", style: { "justify-content": "space-between", "margin-top": "4px" } },
        [el("span", { text: loLabel }), el("span", { text: hiLabel })])
    ]);
  };
  DT.pbar = function (v) {
    if (bad(v)) return el("span", { class: "muted", text: "—" });
    return el("span", { title: fmt.num(v, 0) + "/100", "aria-label": fmt.num(v, 0) + " trên 100" },
      [el("span", { class: "pbar" }, el("i", { style: { width: v + "%" } })), " ", el("span", { class: "num small", text: fmt.num(v, 0) })]);
  };
  DT.field = function (label, control) { return el("label", { class: "field" }, [label, control]); };
  DT.select = function (id, options, value, onchange) {
    var s = el("select", { id: id, onchange: function () { onchange(s.value); } }, options.map(function (o) {
      return el("option", { value: o[0], text: o[1], selected: String(o[0]) === String(value) });
    }));
    return s;
  };
  DT.chips = function (items, value, onchange, label) {
    var box = el("div", { class: "chips", role: "group", "aria-label": label });
    function draw() {
      box.replaceChildren.apply(box, items.map(function (it) {
        return el("button", { type: "button", class: "chip", "aria-pressed": String(it[0] === value), text: it[1],
          onclick: function () { value = it[0]; draw(); onchange(value); } });
      }));
    }
    draw();
    return box;
  };
  DT.emptyState = function (text) { return el("div", { class: "empty", text: text }); };

  // Bảng số liệu đi kèm biểu đồ đường: giá trị cuối mỗi tháng của từng chuỗi (mới nhất ở trên, tối đa 120 dòng).
  DT.monthlyTable = function (series, valueFmt, firstHead) {
    var keys = {}, order = [];
    series.forEach(function (s) {
      s.t.forEach(function (d, i) {
        var k = fmt.dayIso(d).slice(0, 7);
        if (!keys[k]) { keys[k] = {}; order.push(k); }
        keys[k][s.name] = [d, s.v[i]];                              // quan sát sau ghi đè → còn lại giá trị cuối tháng
      });
    });
    order.sort().reverse();
    return { head: [firstHead || "Cuối tháng"].concat(series.map(function (s) { return s.name; })),
      rows: order.slice(0, 120).map(function (k) {
        return [k.slice(5) + "/" + k.slice(0, 4)].concat(series.map(function (s) { var c = keys[k][s.name]; return c ? valueFmt(c[1]) : "—"; }));
      }) };
  };

  // Liên kết giới thiệu (nếu người vận hành bật): luôn có nhãn, rel="sponsored", không lẫn vào bảng số liệu.
  DT.affiliateBox = function (where) {
    var items = ((DT.meta && DT.meta.affiliates) || []).filter(function (a) { return a.where.indexOf(where) >= 0 && /^https:\/\//.test(a.url); });
    if (!items.length) return null;
    return el("aside", { class: "panel aff", "aria-label": "Liên kết giới thiệu" }, [
      el("div", { class: "small muted", text: "Liên kết giới thiệu · người làm trang có thể nhận hoa hồng, bạn không trả thêm. Không phải lời khuyên chọn đối tác." }),
      el("ul", {}, items.map(function (a) {
        return el("li", {}, [el("a", { href: a.url, target: "_blank", rel: "sponsored noopener", text: a.name }), a.text ? el("span", { class: "muted", text: " · " + a.text }) : null]);
      }))]);
  };

  // Ghi nhớ nhẹ trong trình duyệt; hỏng thì lặng lẽ bỏ qua.
  DT.store = {
    get: function (k, dflt) { try { var v = localStorage.getItem(k); return v == null ? dflt : JSON.parse(v); } catch (e) { return dflt; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  };
})();
