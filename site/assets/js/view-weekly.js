// Tổng kết tuần: danh sách và từng bài. Nội dung do bước dựng tạo từ số liệu (src/dautu/weekly.py).
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;
  DT.views.weekly = function () {
    return DT.load("weekly").then(function (w) {
      var root = el("section", { class: "view" }, [el("header", {}, [el("h1", { text: "Tổng kết tuần" }),
        el("p", { class: "lede", text: "Mỗi thứ Bảy: chỉ số, thanh khoản, khối ngoại, nhóm ngành, mã biến động mạnh, vàng và đô la của tuần vừa qua. Toàn bộ là số liệu mô tả, không phải dự báo." })])]);
      if (!w.reports.length) { root.appendChild(DT.emptyState("Bài đầu tiên sẽ có vào thứ Bảy tới.")); return root; }
      root.appendChild(el("div", { class: "wk-list" }, w.reports.map(function (r) {
        return el("a", { href: "#tuan-" + r.slug }, [el("span", { class: "wk-when", text: r.span }), el("b", {}, ["VN-Index " + fmt.num(r.last, 2) + "  ", DT.delta(r.chg, 2)]), el("span", { text: r.summary })]);
      })));
      if (document.documentElement.getAttribute("data-live")) root.appendChild(el("p", { class: "note", style: { "margin-top": "16px" } }, ["Theo dõi bằng trình đọc tin: ", el("a", { href: "feed.xml", text: "nguồn RSS" }), "."]));
      return root;
    });
  };
  DT.views.weeklyItem = function (slug) {
    if (!/^\d{4}-\d\d-\d\d$/.test(slug)) return Promise.reject(new Error("không có bài này"));
    return DT.load("tuan-" + slug).then(function (a) {
      var body = el("div", { class: "prose weekly", html: a.html });            // HTML do bước dựng tạo, chữ đã được thoát ký tự
      body.querySelectorAll("a[data-sym]").forEach(function (x) { x.setAttribute("href", "#co-phieu-" + x.getAttribute("data-sym")); });
      return el("section", { class: "view" }, [el("p", { class: "small" }, el("a", { href: "#tong-ket-tuan", text: "‹ Tổng kết tuần" })),
        el("header", {}, [el("h1", { text: a.title }), el("p", { class: "lede", text: a.summary })]), body]);
    });
  };
  // Thẻ bài mới nhất trên trang Tổng quan.
  DT.weeklyCard = function () {
    var w = DT.meta && DT.meta.weekly;
    if (!w) return null;
    return el("section", { class: "sec", id: "weekly-card" }, el("a", { class: "wk-card", href: "#tuan-" + w.slug }, [
      el("span", { class: "wk-when", text: "Tổng kết tuần " + w.span }), el("b", { text: w.title.replace(/^[^:]*:\s*/, "") }), el("span", { text: w.summary }), el("span", { class: "wk-more", text: "Đọc bài tổng kết" })]));
  };
})();
