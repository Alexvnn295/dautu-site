// Kiến thức, trang thông tin (phương pháp, miễn trừ, quyền riêng tư, giới thiệu) và Trạng thái dữ liệu.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt;

  DT.views.knowledge = function () {
    return DT.load("knowledge").then(function (k) {
      var root = el("section", { class: "view" });
      root.appendChild(el("header", {}, [el("h1", { text: "Kiến thức đầu tư" }),
        el("p", { class: "lede", text: "Giải thích ngắn các khái niệm xuất hiện trên trang này, kèm cách tính và chỗ dễ hiểu sai, xếp theo từng kênh đầu tư." })]));
      var GROUPS = [["", "Nền tảng"], ["phan-bo", "Phân bổ và dự phòng"], ["tiet-kiem", "Tiết kiệm và chứng chỉ tiền gửi"], ["chung-khoan", "Chứng khoán và quỹ"], ["vang", "Vàng"], ["bat-dong-san", "Bất động sản"], ["bao-hiem-huu-tri", "Bảo hiểm và hưu trí"], ["kinh-doanh", "Kinh doanh và khởi nghiệp"], ["ngoai-hoi", "Ngoại hối và tài sản số"]];
      GROUPS.forEach(function (g) {
        var list = k.articles.filter(function (a) { return (a.group || "") === g[0]; });
        if (list.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: g[1] }), el("div", { class: "alist" }, list.map(function (a) {
          return el("a", { href: "#bai-" + a.slug }, [el("b", { text: a.title }), el("span", { text: a.summary })]);
        }))]));
      });
      return root;
    });
  };

  function contentView(item, back) {
    var root = el("section", { class: "view" });
    if (back) root.appendChild(el("p", { class: "small" }, el("a", { href: back[0], text: "‹ " + back[1] })));
    root.appendChild(el("header", {}, [el("h1", { text: item.title }), item.summary ? el("p", { class: "lede", text: item.summary }) : null]));
    root.appendChild(el("div", { class: "prose", html: item.html }));          // nội dung do website soạn, không phải dữ liệu ngoài
    if (item.updated) root.appendChild(el("p", { class: "note", style: { "margin-top": "18px" }, text: "Cập nhật " + fmt.date(item.updated) + "." }));
    return root;
  }
  DT.views.article = function (slug) {
    return DT.load("knowledge").then(function (k) {
      var a = k.articles.filter(function (x) { return x.slug === slug; })[0];
      if (!a) throw new Error("không có bài viết này");
      return contentView(a, ["#kien-thuc", "Kiến thức đầu tư"]);
    });
  };
  DT.views.page = function (slug) {
    return DT.load("knowledge").then(function (k) {
      var p = k.pages.filter(function (x) { return x.slug === slug; })[0];
      if (!p) throw new Error("không có trang “" + slug + "”");
      return contentView(p, null);
    });
  };

  DT.views.status = function () {
    return DT.loadAll(["meta", "build"]).then(function (r) {
      var m = r[0], b = r[1], root = el("section", { class: "view" });
      var names = { indices: "Chỉ số thị trường", stocks: "Giá cổ phiếu", funds: "NAV quỹ mở", channels: "So sánh kênh" };
      var SETS = { prices: "Giá cổ phiếu", indices: "Chỉ số", navs: "NAV quỹ", cross: "Đối chiếu nguồn", packs: "Gói dữ liệu", gold: "Vàng", usd: "Tỷ giá" };
      root.appendChild(el("header", {}, [el("h1", { text: "Trạng thái dữ liệu" }),
        el("p", { class: "lede", text: (m.hidden && m.hidden.length ? "Số liệu thật lấy tự động từ API công khai" + (m.snapshot ? ", chốt đến phiên " + fmt.date(m.snapshot.asof) : "") + ". " : m.mode === "demo" ? "Trang đang chạy bằng dữ liệu mẫu (mô phỏng). " : "") + "Lượt cập nhật gần nhất: " + fmt.date(m.asof) + ". Bảng dưới cho biết mỗi bộ số liệu mới đến ngày nào và lấy từ đâu." })]));
      root.appendChild(DT.plainTable({ text: true, head: ["Bộ dữ liệu", "Số liệu đến ngày", "Số mục", "Nguồn"], rows: Object.keys(m.datasets).map(function (k) {
        var d = m.datasets[k]; return [names[k] || k, fmt.date(d.asof), String(m.counts[k] != null ? m.counts[k] : "—"), d.source || (m.mode === "demo" ? "Mô phỏng" : "—")];
      }) }));
      var q = m.quality || { errors: 0, warnings: 0, items: [] };
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Kiểm tra chất lượng" }),
        el("div", { class: "tiles" }, [DT.tile("Chuỗi bị loại vì lỗi", String(q.dropped || 0)), DT.tile("Cảnh báo", String(q.warnings)), DT.tile("Số tệp trong bản dựng", String(b.files)), DT.tile("Mã bản dựng", b.build_id)]),
        q.items && q.items.length ? el("div", { style: { "margin-top": "14px" } }, DT.plainTable({ text: true, head: ["Mức", "Bộ dữ liệu", "Mục", "Nội dung"], rows: q.items.slice(0, 40).map(function (i) {
          return [i.level === "error" ? "Lỗi" : "Cảnh báo", SETS[i.dataset] || i.dataset, i.key, i.msg];
        }) })) : el("p", { class: "note", style: { "margin-top": "10px" }, text: "Không có cảnh báo nào trong lượt chạy này." })]));
      var health = Object.keys(m.health || {});
      if (health.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Các nguồn đã gọi" }), DT.plainTable({ text: true, head: ["Nguồn", "Máy chủ", "Thành công", "Lỗi gần nhất"],
        rows: health.map(function (k) { var h = m.health[k]; return [k, h.host, h.ok + "/" + h.calls, h.last_error || "—"]; }) })]));
      if (m.notes && m.notes.length) root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Ghi chú của lượt chạy" }),
        el("ul", { class: "prose" }, m.notes.map(function (n) { return el("li", { text: n }); }))]));
      root.appendChild(el("p", { class: "note", style: { "margin-top": "20px" } }, ["Cách tính từng chỉ số xem tại ", el("a", { href: "#phuong-phap", text: "Phương pháp và nguồn dữ liệu" }), "."]));
      return root;
    });
  };
})();
