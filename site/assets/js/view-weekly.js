// Đánh giá thị trường: bài theo tuần, tháng, quý, năm và dòng sự kiện. Nội dung do bước dựng tạo (src/dautu/weekly.py, review.py).
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  var TABS = [["", "Mới nhất"], ["tuan", "Tuần", "week"], ["thang", "Tháng", "month"], ["quy", "Quý", "quarter"], ["nam", "Năm", "year"], ["su-kien", "Sự kiện"]];
  function card(r) {
    return el("a", { href: "#" + r.route }, [el("span", { class: "wk-when", text: (r.kind === "week" ? "Tuần " : "") + r.span }),
      el("b", {}, [fmt.num(r.last, 2) + "  ", DT.delta(r.chg, 2)]), el("span", { text: r.summary })]);
  }
  function eventItem(e) {
    var r = e.react;
    return el("li", { "data-group": e.group }, [el("div", {}, [
      el("p", { class: "rv-when" }, [e.when || fmt.date(e.date), el("i", { text: e.group })]), el("b", { text: e.title }),
      el("p", {}, [e.text + " ", el("a", { href: e.url, target: "_blank", rel: "noopener nofollow", text: e.source })]),
      r ? el("p", { class: "rv-react" }, [r.name + " phiên " + fmt.date(r.date).slice(0, 5) + ": ", DT.delta(r.d1, 2)].concat(r.d5 === undefined ? [] : ["; sau 5 phiên: ", DT.delta(r.d5, 2)])) : null])]);
  }
  function eventList(evs) { return el("ul", { class: "rv-events plain" }, evs.map(eventItem)); }
  function future(w) { var last = String(DT.meta.asof); return w.events.filter(function (e) { return e.date > last; }).reverse(); }

  DT.views.weekly = function (tab) {
    tab = tab || "";
    if (!TABS.some(function (t) { return t[0] === tab; })) tab = "";
    return DT.load("weekly").then(function (w) {
      var root = el("section", { class: "view" }, [el("header", {}, [el("h1", { text: tab === "su-kien" ? "Sự kiện quan trọng" : "Đánh giá thị trường" }),
        el("p", { class: "lede", text: tab === "su-kien" ? "Các mốc chính sách, vĩ mô, quốc tế và doanh nghiệp, kèm phản ứng của VN-Index." : "Trạng thái thị trường theo tuần, tháng, quý và năm: năm tiêu chí, điều chi phối và các sự kiện quan trọng." })]),
      el("nav", { class: "rv-tabs", "aria-label": "Loại bài" }, TABS.map(function (t) {
        var a = el("a", { href: "#" + (t[0] === "su-kien" ? "su-kien" : "danh-gia-thi-truong" + (t[0] ? "-" + t[0] : "")), text: t[1] });
        if (t[0] === tab) a.setAttribute("aria-current", "page");
        return a;
      }))]);
      var next = future(w), past = w.events.filter(function (e) { return e.date <= String(DT.meta.asof); });
      if (tab === "su-kien") {
        if (next.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Sắp tới" }), eventList(next)]));
        var groups = ["Tất cả"].concat(past.map(function (e) { return e.group; }).filter(function (g, i, a) { return a.indexOf(g) === i; }));
        var box = el("div", {}, eventList(past)), pick = el("div", { class: "rv-pick", role: "group", "aria-label": "Lọc theo nhóm" });
        groups.forEach(function (g, i) {
          var b = el("button", { type: "button", class: "chip", text: g, "aria-pressed": i ? "false" : "true" });
          b.addEventListener("click", function () {
            pick.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
            box.replaceChildren(eventList(past.filter(function (e) { return !i || e.group === g; })));
          });
          pick.appendChild(b);
        });
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Đã diễn ra" }), pick, box,
          el("p", { class: "note", text: "Phản ứng tính so với phiên liền trước tin. Hai việc xảy ra gần nhau không có nghĩa việc này gây ra việc kia." })]));
        return root;
      }
      var kind = (TABS.filter(function (t) { return t[0] === tab; })[0] || [])[2];
      if (kind) {
        var list = w.reports.filter(function (r) { return r.kind === kind; });
        root.appendChild(list.length ? el("div", { class: "wk-list" }, list.map(function (r) {
          return el("a", { href: "#" + r.route }, [el("span", { class: "wk-when", text: r.span }), el("b", {}, ["VN-Index " + fmt.num(r.last, 2) + "  ", DT.delta(r.chg, 2)]), el("span", { text: r.summary })]);
        })) : DT.emptyState("Chưa có bài cho mục này."));
        return root;
      }
      root.appendChild(el("div", { class: "rv-grid" }, ["week", "month", "quarter", "year"].map(function (k) {
        var r = w.reports.filter(function (x) { return x.kind === k; })[0];
        return r ? card(r) : null;
      })));
      if (next.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Sự kiện sắp tới" }), eventList(next.slice(0, 4))]));
      if (past.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Sự kiện gần đây" }), eventList(past.slice(0, 5)), el("p", {}, el("a", { href: "#su-kien", text: "Xem tất cả sự kiện" }))]));
      if (document.documentElement.getAttribute("data-live")) root.appendChild(el("p", { class: "note" }, ["Theo dõi bằng trình đọc tin: ", el("a", { href: "feed.xml", text: "nguồn RSS" }), "."]));
      return root;
    });
  };
  DT.views.weeklyItem = function (route) {
    if (!/^(tuan-\d{4}-\d\d-\d\d|danh-gia-\d{4}(-\d\d|-q[1-4])?)$/.test(route)) return Promise.reject(new Error("không có bài này"));
    return DT.load(route).then(function (a) {
      var body = el("div", { class: "prose weekly", html: a.html });            // HTML do bước dựng tạo, chữ đã được thoát ký tự
      body.querySelectorAll("a[data-sym]").forEach(function (x) { x.setAttribute("href", "#co-phieu-" + x.getAttribute("data-sym")); });
      var t = TABS.filter(function (x) { return x[2] === a.kind; })[0] || TABS[0];
      return el("section", { class: "view" }, [el("p", { class: "small" }, el("a", { href: "#danh-gia-thi-truong-" + t[0], text: "‹ Đánh giá thị trường: " + t[1].toLowerCase() })),
        el("header", {}, [el("h1", { text: a.title }), el("p", { class: "lede", text: a.summary })]), body]);
    });
  };
  // Khối trên trang Tổng quan: bài mới nhất của từng kỳ và ba mốc sắp tới.
  DT.weeklyCard = function () {
    var w = (DT.meta && DT.meta.weekly) || [], ev = (DT.meta && DT.meta.events) || [];
    if (!w.length) return null;
    return el("section", { class: "sec", id: "weekly-card" }, [el("h2", { text: "Đánh giá thị trường" }), el("div", { class: "rv-grid" }, w.map(card)),
      ev.length ? el("ul", { class: "rv-next" }, ev.map(function (e) { return el("li", {}, [el("span", { class: "muted", text: (e.when || fmt.date(e.date)) + ": " }), e.title]); })) : null,
      el("p", {}, el("a", { href: "#su-kien", text: "Xem tất cả sự kiện" }))]);
  };
})();
