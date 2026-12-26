// Khởi động: điều hướng theo #tên-trang, dải bảng điện, nhãn dữ liệu mẫu.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  var app = document.getElementById("app");
  DT.build = document.documentElement.getAttribute("data-build") || "";
  var NAV_OF = { home: "tong-quan", channels: "kenh-dau-tu", funds: "quy-mo", fund: "quy-mo", stocks: "co-phieu", stock: "co-phieu",
    tools: "cong-cu", portfolio: "danh-muc", knowledge: "kien-thuc", article: "kien-thuc", watch: "theo-doi", pricing: "bang-gia", weekly: "danh-gia-thi-truong", weeklyItem: "danh-gia-thi-truong", realty: "bat-dong-san", crypto: "crypto", groups: "kenh" };

  function parse() {
    var h = "";
    try { h = decodeURIComponent(location.hash.replace(/^#/, "")); } catch (e) { h = ""; }
    if (!h || h === "tong-quan") return ["home", null];
    if (h === "kenh-dau-tu") return ["channels", null];
    if (h === "quy-mo") return ["funds", null];
    if (h.indexOf("quy-mo-") === 0) return ["fund", h.slice(7)];
    if (h === "co-phieu") return ["stocks", null];
    if (["co-phieu-ban-do", "co-phieu-nganh", "co-phieu-so-sanh"].indexOf(h) >= 0) return ["stocks", h.slice(9)];
    if (h.indexOf("co-phieu-") === 0) return ["stock", h.slice(9)];
    if (h === "danh-gia-thi-truong") return ["weekly", null];
    if (h === "tong-ket-tuan") return ["weekly", "tuan"];                          // đường dẫn cũ
    if (h === "bat-dong-san") return ["realty", null];
    if (["kenh", "so-sanh-kenh", "tiet-kiem", "chung-khoan", "bao-hiem-huu-tri", "kinh-doanh", "ngoai-hoi"].indexOf(h) >= 0) return ["groups", h];
    if (h === "crypto") return ["crypto", null];
    if (h === "su-kien") return ["weekly", "su-kien"];
    if (h.indexOf("danh-gia-thi-truong-") === 0) return ["weekly", h.slice(20)];
    if (h.indexOf("tuan-") === 0 || h.indexOf("danh-gia-") === 0) return ["weeklyItem", h];
    if (h === "cong-cu") return ["tools", null];
    if (h === "danh-muc") return ["portfolio", null];
    if (h === "kien-thuc") return ["knowledge", null];
    if (h.indexOf("bai-") === 0) return ["article", h.slice(4)];
    if (h === "du-lieu") return ["status", null];
    if (h === "theo-doi") return ["watch", null];
    if (h === "bang-gia") return ["pricing", null];
    if (h === "tai-khoan") return ["account", null];
    if (h === "lien-he") return ["contact", null];
    if (h === "lien-he-doi-tac") return ["contact", "Hợp tác và đối tác"];
    if (h === "doi-tac") return ["partners", null];
    if (h === "hoi-dap") return ["faq", null];
    return ["page", h];
  }

  var VIEW_DATA = { channels: "channels", funds: "funds", fund: "funds", stocks: "stocks", stock: "stocks", weekly: "weekly", realty: "realty", crypto: "crypto", groups: "groups" };
  DT.isHidden = function (key) { if (key === "realty" || key === "crypto" || key === "groups") return !(DT.meta && DT.meta[key]); if (key === "weekly") return !(DT.meta && DT.meta.weekly && DT.meta.weekly.length); return !!(DT.meta && DT.meta.hidden && DT.meta.hidden.indexOf(key) >= 0); };
  function waitingView() {
    return el("section", { class: "view" }, [el("header", {}, [el("h1", { text: "Mục này mở khi có dữ liệu thật" }),
      el("p", { class: "lede", text: "Trang chỉ hiển thị số liệu đã kiểm chứng. Mục này sẽ xuất hiện sau lượt lấy dữ liệu tự động đầu tiên." })]),
      el("p", {}, [el("a", { href: "#tong-quan", text: "Về trang Tổng quan" }), DT.meta && DT.meta.site.url && DT.meta.site.url.indexOf(location.host) < 0 ? el("span", {}, [" · ", el("a", { href: DT.meta.site.url + location.hash, target: "_blank", rel: "noopener", text: "Mở trên website" })]) : null])]);
  }

  // Menu nhóm: đánh dấu trang đang xem, hàng chuyển nhanh, đóng khi bấm ra ngoài, nhấn Esc hoặc sang trang khác.
  var groups = [].slice.call(document.querySelectorAll(".nav-group"));
  function closeMenu(except) { groups.forEach(function (g) { if (g !== except) g.open = false; }); }
  function markNav(key) {
    var links = [].slice.call(document.querySelectorAll(".nav a")), hash = location.hash.replace(/^#/, "");
    if (links.some(function (a) { return a.getAttribute("data-nav") === hash; })) key = hash;       // trang có mục riêng trong menu thì ưu tiên mục đó
    links.forEach(function (a) { if (a.getAttribute("data-nav") === key) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    var sub = document.getElementById("subnav"), here = null;
    groups.forEach(function (g) { var on = !!g.querySelector("a[aria-current]"); g.classList.toggle("on", on); if (on) here = g; });
    closeMenu();
    if (!sub) return;
    var peers = here ? [].slice.call(here.querySelectorAll(".nav-panel a")).filter(function (a) { return !a.hidden; }) : [];
    sub.hidden = peers.length < 2;
    sub.replaceChildren.apply(sub, peers.map(function (a) { var c = el("a", { href: a.getAttribute("href"), text: a.querySelector("b").textContent }); if (a.hasAttribute("aria-current")) c.setAttribute("aria-current", "page"); return c; }));
    var cur = sub.querySelector("[aria-current]");
    if (cur) sub.scrollLeft = cur.offsetLeft - sub.offsetLeft - 24;
  }
  groups.forEach(function (g) { g.addEventListener("toggle", function () { if (g.open) closeMenu(g); }); });
  document.addEventListener("click", function (e) {
    if (e.target.closest("#menu-btn")) {                                                     // điện thoại: mở menu là thấy ngay nhóm đang xem
      if (document.body.classList.contains("nav-open")) groups.forEach(function (g) { g.open = g.classList.contains("on"); });
    } else if (!e.target.closest(".nav-group")) closeMenu(); else if (e.target.closest(".nav-panel a")) closeMenu();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var open = groups.filter(function (g) { return g.open; })[0];
    if (open) { var inside = open.contains(document.activeElement); open.open = false; if (inside) open.querySelector("summary").focus(); }
  });

  var token = 0;
  function render() {
    var r = parse(), my = ++token, navKey = NAV_OF[r[0]];
    if (VIEW_DATA[r[0]] && DT.isHidden(VIEW_DATA[r[0]])) r = ["waiting", null];
    DT.themeListeners.length = 0; DT.liveListeners.length = 0; DT.cryptoListeners.length = 0;
    if (DT.acct) DT.acct.viewListeners.length = 0;
    markNav(navKey);
    app.replaceChildren(el("p", { class: "muted", text: "Đang tải dữ liệu…" }));
    Promise.resolve().then(function () { return r[0] === "waiting" ? waitingView() : DT.views[r[0]](r[1]); }).then(function (node) {
      if (my !== token) return;
      app.replaceChildren(node);
      DT.sweepCharts();
      var h1 = node.querySelector("h1");
      document.title = (h1 ? h1.textContent + " | " : "") + DT.siteName;
      window.scrollTo(0, 0);
    }).catch(function (e) {
      if (my !== token) return;
      app.replaceChildren(el("div", { class: "empty" }, [
        el("p", { text: "Không hiển thị được trang này: " + (e && e.message ? e.message : "lỗi không rõ") + "." }),
        el("p", { style: { "margin-top": "10px" } }, el("button", { type: "button", class: "btn", text: "Tải lại", onclick: render }))]));
    });
  }

  function boardCell(label, value, change, cls) {
    return el("div", { class: "cell" }, [el("span", { class: "k", text: label }), el("span", { class: "v " + (cls || ""), text: value }),
      change ? el("span", { class: "c " + (cls || ""), text: change }) : null]);
  }
  var boardMarket = null;
  function drawBoard(market) {
    boardMarket = market;
    var wrap = document.querySelector("#board .wrap"), cells = [];
    if (market.board) market = market.board;          // số liệu thật nhập tay, khi trang còn chạy dữ liệu mẫu
    if (market.live) cells.push(el("div", { class: "cell live" + (market.live.open ? " on" : ""), id: "live-cell" }, [el("span", { class: "k", text: market.live.open ? "Trong phiên" : "Chốt phiên" }), el("span", { class: "v", text: market.live.open ? market.live.time : fmt.date(market.live.date).slice(0, 5) })]));
    market.indices.forEach(function (ix) {
      var c = ix.chg_1d, cls = c > 0 ? "b-up" : c < 0 ? "b-down" : "b-ref";
      cells.push(boardCell(ix.name, fmt.num(ix.last, 2), (c > 0 ? "▲ " : c < 0 ? "▼ " : "") + fmt.num(Math.abs(ix.pts_1d), 2) + " (" + fmt.pct(c, 2) + ")", cls));
    });
    var s = market.spot || {};
    if (s.gold) {
      var g = s.gold.chg_1d || 0, gc = g > 0 ? "b-up" : g < 0 ? "b-down" : "b-ref";
      cells.push(boardCell(s.gold.name + " · bán ra", fmt.num(s.gold.sell / 1e6, 2) + " tr/lượng",
        g ? (g > 0 ? "▲ " : "▼ ") + fmt.num(Math.abs(g) / 1e6, 1) + " tr" : "", g ? gc : "b-ref"));
    }
    if (s.gold_world) {
      var w = s.gold_world.chg_1d || 0, wc = w > 0 ? "b-up" : w < 0 ? "b-down" : "b-ref";
      cells.push(boardCell("Vàng thế giới", fmt.num(s.gold_world.usd_oz, 0) + " USD/oz", w ? (w > 0 ? "▲ " : "▼ ") + fmt.num(Math.abs(w), 0) : "", wc));
    }
    if (s.usd) cells.push(boardCell("USD · bán ra", fmt.num(s.usd.sell, 0) + " ₫", "", "b-ref"));
    var btc = DT.cryptoNow("BTC");
    if (btc) cells.push(boardCell("Bitcoin" + (btc.live ? " · 24 giờ" : ""), fmt.num(btc.price, 0) + " USD", (btc.chg > 0 ? "▲ " : btc.chg < 0 ? "▼ " : "") + fmt.pct(btc.chg, 1), btc.chg > 0 ? "b-up" : btc.chg < 0 ? "b-down" : "b-ref"));
    if (s.deposit) cells.push(boardCell("Tiền gửi 12 tháng", fmt.num(s.deposit.rate_12m, 1) + "%/năm", "", "b-ref"));
    if (!cells.length) cells.push(boardCell("Thị trường", "Chưa có dữ liệu", "", "b-ref"));
    wrap.replaceChildren.apply(wrap, cells);
  }

  DT.loadAll(["meta", "market"]).then(function (r) {
    var meta = r[0];
    DT.meta = meta; DT.siteName = meta.site.name;
    DT.acct.setMarket(r[1]);
    if (!DT.isHidden("stocks")) DT.load("stocks").then(function (s) { DT.acct.setStocks(s.rows); }).catch(function () { /* trang Cổ phiếu tự báo lỗi */ });
    DT.load("commerce").then(function (c) { DT.acct.commerce = c; }).catch(function () { /* không có gói: dùng giới hạn mặc định */ });
    var news = document.getElementById("ftr-news");
    if (news) news.replaceChildren(DT.signupForm("newsletter", { idSuffix: "ftr" }));
    if (DT.ambient && DT.ambient.setClimate) DT.ambient.setClimate(meta.climate);
    var NAV_DATA = { "kenh-dau-tu": "channels", "quy-mo": "funds", "co-phieu": "stocks", "danh-gia-thi-truong": "weekly", "bat-dong-san": "realty", "crypto": "crypto", "kenh": "groups", "su-kien": "weekly", "co-phieu-ban-do": "stocks",
      "tiet-kiem": "groups", "chung-khoan": "groups", "bao-hiem-huu-tri": "groups", "kinh-doanh": "groups", "ngoai-hoi": "groups", "so-sanh-kenh": "groups" };
    document.querySelectorAll(".nav a").forEach(function (a) { var k = NAV_DATA[a.getAttribute("data-nav")]; if (k && DT.isHidden(k)) a.hidden = true; });
    groups.forEach(function (g) { g.hidden = !g.querySelector(".nav-panel a:not([hidden])"); });
    if (meta.hidden && meta.hidden.length) {
      var hf = document.getElementById("demo-flag");
      var off = [["stocks", "cổ phiếu"], ["funds", "quỹ mở"]].filter(function (x) { return DT.isHidden(x[0]); }).map(function (x) { return x[1]; });
      var waiting = off.length ? "Mục " + off.join(" và ") + " sẽ mở khi có dữ liệu tự động. " : "";
      hf.hidden = false; hf.classList.add("preview");
      hf.querySelector(".wrap").replaceChildren(
        el("b", { text: "Số liệu thật, đã đối chiếu" + (meta.snapshot ? ", chốt đến phiên " + fmt.date(meta.snapshot.asof) : "") + "." }),
        document.createTextNode((document.documentElement.getAttribute("data-live") ? " Trong giờ giao dịch, chỉ số và giá cổ phiếu tự cập nhật mỗi phút, có thể trễ vài phút." : "") + " " + waiting),
        meta.snapshot ? el("details", { class: "src" }, [el("summary", { text: "Nguồn số liệu" }),
          el("ul", {}, meta.snapshot.sources.map(function (s) { return el("li", { text: s }); }))]) : null);
    } else if (meta.mode === "demo") {
      var flag = document.getElementById("demo-flag");
      flag.hidden = false;
      if (meta.snapshot && meta.snapshot.asof) {
        flag.querySelector(".wrap").replaceChildren(
          el("b", { text: "Dải giá trên cùng và khối Thị trường cổ phiếu là số liệu thật ngày " + fmt.date(meta.snapshot.asof) + "." }),
          document.createTextNode(" Biểu đồ so sánh kênh, danh sách mã và quỹ vẫn là dữ liệu mẫu cho tới khi hệ thống lấy dữ liệu tự động chạy lần đầu. "),
          el("details", { class: "src" }, [el("summary", { text: "Nguồn số liệu thật" }),
            el("ul", {}, meta.snapshot.sources.map(function (s) { return el("li", { text: s }); }))]));
      }
    }
    var asof = document.getElementById("asof");
    if (asof) asof.textContent = fmt.date(meta.asof);
    drawBoard(r[1]);
    DT.startLive(r[1], function (m) { DT.market = m; DT.acct.setMarket(m); drawBoard(m); });
    DT.startCrypto(function () { drawBoard(boardMarket); });
  }).catch(function () { DT.siteName = document.title; }).then(function () {
    window.addEventListener("hashchange", render);
    render();
  });
})();
