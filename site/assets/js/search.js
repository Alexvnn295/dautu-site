// Tìm kiếm toàn trang (Ctrl+K hoặc phím /): trang, công cụ, chỉ số, mã, quỹ, bài kiến thức, câu hỏi thường gặp.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, C = window.DTCommerce;
  var PAGES = [
    ["tong-quan", "Tổng quan thị trường", "trang chu chi so vang do la phien"],
    ["theo-doi", "Theo dõi và cảnh báo", "watchlist danh sach theo doi canh bao nguong gia"],
    ["danh-gia-thi-truong", "Đánh giá thị trường", "bai danh gia tuan thang quy nam tong ket nhan lai thi truong weekly", "weekly"],
    ["bat-dong-san", "Bất động sản", "nha dat can ho chung cu gia nha vay mua nha lai suat cho thue khu cong nghiep dia oc", "realty"],
    ["kenh", "Sáu nhóm kênh đầu tư", "kenh dau tu so sanh cac kenh danh muc dau tu vao dau", "groups"],
    ["so-sanh-kenh", "So sánh nhiều kênh đầu tư", "cong cu danh gia so sanh phan bo ty trong uu tien gia dinh rui ro", "groups"],
    ["tiet-kiem", "Tiết kiệm và chứng chỉ tiền gửi", "gui tiet kiem lai suat ngan hang chung chi tien gui bao hiem tien gui", "groups"],
    ["chung-khoan", "Chứng khoán và chứng chỉ quỹ", "co phieu quy mo etf chung chi quy", "groups"],
    ["bao-hiem-huu-tri", "Bảo hiểm liên kết đầu tư và quỹ hưu trí", "bao hiem nhan tho lien ket don vi lien ket chung huu tri huu bo sung", "groups"],
    ["kinh-doanh", "Kinh doanh và khởi nghiệp", "khoi nghiep ho kinh doanh thue hoa von mo quan doanh nghiep", "groups"],
    ["ngoai-hoi", "Ngoại hối", "forex ngoai te usd do la don bay san", "groups"],
    ["crypto", "Thị trường crypto", "tien so tien ma hoa tai san ma hoa bitcoin btc ethereum eth coin binance san cap phep thue", "crypto"],
    ["su-kien", "Sự kiện quan trọng", "lich su kien fed thue nang hang ftse moc tin", "weekly"],
    ["cong-cu", "Công cụ tính", "lai kep phi thue muc tieu tich luy calculator"],
    ["danh-muc", "Danh mục của tôi", "portfolio so danh muc ty trong lai lo"],
    ["kien-thuc", "Kiến thức đầu tư", "bai viet hoc"],
    ["bang-gia", "Bảng giá và gói Pro", "pro gia goi dang ky nang cap thanh toan"],
    ["tai-khoan", "Tài khoản", "dang nhap du lieu cua toi xoa xuat"],
    ["hoi-dap", "Câu hỏi thường gặp", "faq hoi dap"],
    ["lien-he", "Liên hệ", "gop y bao loi email"],
    ["doi-tac", "Đối tác và hợp tác", "tai tro quang cao nhung widget lop hoc"],
    ["phuong-phap", "Phương pháp và nguồn dữ liệu", "nguon cach tinh"],
    ["du-lieu", "Trạng thái dữ liệu", "cap nhat nguon chat luong"],
    ["kenh-dau-tu", "So sánh kênh đầu tư", "kenh tiet kiem vang usd co phieu", "channels"],
    ["quy-mo", "Quỹ mở", "quy nav", "funds"],
    ["co-phieu", "Bộ lọc cổ phiếu", "co phieu loc ma vn30 chung khoan", "stocks"],
    ["co-phieu-ban-do", "Bản đồ nhiệt cổ phiếu", "heatmap ban do nhiet nganh", "stocks"],
    ["co-phieu-nganh", "Cổ phiếu theo ngành", "nganh ngan hang bat dong san chung khoan thep", "stocks"],
    ["co-phieu-so-sanh", "So sánh cổ phiếu", "so sanh ma compare", "stocks"]
  ];
  var index = null;

  function build() {
    if (index) return Promise.resolve(index);
    var items = PAGES.filter(function (p) { return !p[3] || !DT.isHidden(p[3]); }).map(function (p) {
      return { title: p[1], keywords: p[2], kind: "Trang", href: "#" + p[0], boost: 3 };
    });
    var q = DT.acct.quotes();
    Object.keys(q).forEach(function (k) {
      if (q[k].href) return;                       // cổ phiếu có mục riêng bên dưới
      items.push({ title: q[k].name, keywords: k + " " + q[k].kind, kind: q[k].kind, href: "#theo-doi", boost: 5,
        meta: fmt.num(q[k].value, q[k].digits) + " " + q[k].unit });
    });
    var jobs = [DT.load("knowledge").then(function (kn) {
      kn.articles.forEach(function (a) { items.push({ title: a.title, keywords: a.summary, kind: "Kiến thức", href: "#bai-" + a.slug }); });
      kn.pages.forEach(function (p) { if (!items.some(function (i) { return i.href === "#" + p.slug; })) items.push({ title: p.title, kind: "Trang", href: "#" + p.slug }); });
    }).catch(function () {}), DT.load("commerce").then(function (c) {
      (c.faq || []).forEach(function (f, i) { items.push({ title: f.q, keywords: f.a, kind: "Hỏi đáp", href: "#hoi-dap", faq: i }); });
    }).catch(function () {})];
    if (!DT.isHidden("stocks")) jobs.push(DT.load("stocks").then(function (s) {
      s.rows.forEach(function (r) { items.push({ title: r.symbol, keywords: r.name + " " + r.sector, kind: "Cổ phiếu", href: "#co-phieu-" + r.symbol, meta: r.name, boost: 4 }); });
    }).catch(function () {}));
    if (!DT.isHidden("funds")) jobs.push(DT.load("funds").then(function (f) {
      f.rows.forEach(function (r) { items.push({ title: r.code, keywords: r.name + " " + r.manager, kind: "Quỹ mở", href: "#quy-mo-" + r.code, meta: r.manager, boost: 4 }); });
    }).catch(function () {}));
    return Promise.all(jobs).then(function () { index = items; return items; });
  }
  DT.acct.onChange(function () { index = null; });

  DT.openSearch = function () {
    if (document.querySelector(".search-dlg")) return;
    var input = el("input", { type: "search", id: "search-q", class: "search-input", placeholder: "Gõ tên chỉ số, mã, công cụ hoặc câu hỏi", autocomplete: "off",
      role: "combobox", "aria-expanded": "true", "aria-controls": "search-list", "aria-autocomplete": "list" });
    var list = el("ul", { id: "search-list", class: "search-list", role: "listbox", "aria-label": "Kết quả tìm kiếm" });
    var hint = el("p", { class: "small muted search-hint", text: "Mũi tên lên xuống để chọn, Enter để mở, Esc để đóng." });
    var body = el("div", { class: "search-dlg" }, [input, list, hint]);
    var m = DT.modal("Tìm kiếm", body, { focus: "#search-q" });
    m.box.classList.add("modal-search");
    var results = [], active = 0;
    function go(it) {
      m.close();
      if (it.faq != null) { try { sessionStorage.setItem("faq.open", String(it.faq)); } catch (e) { /* bỏ qua */ } }
      if (location.hash === it.href) window.dispatchEvent(new HashChangeEvent("hashchange")); else location.hash = it.href;
    }
    function draw() {
      list.replaceChildren.apply(list, results.map(function (it, i) {
        var li = el("li", { role: "option", id: "sr-" + i, class: "search-item", "aria-selected": String(i === active) }, [
          el("span", { class: "si-title", text: it.title }), el("span", { class: "si-kind", text: it.kind }),
          it.meta ? el("span", { class: "si-meta", text: it.meta }) : null]);
        li.addEventListener("mousedown", function (e) { e.preventDefault(); go(it); });
        return li;
      }));
      if (results.length) input.setAttribute("aria-activedescendant", "sr-" + active); else input.removeAttribute("aria-activedescendant");
      if (!results.length) list.appendChild(el("li", { class: "search-empty", role: "presentation", text: input.value.trim() ? "Không tìm thấy “" + input.value.trim() + "”. Thử tên ngắn hơn hoặc không dấu." : "Gợi ý: VN-Index, vàng, lãi kép, quỹ mở, Pro." }));
    }
    function run() {
      build().then(function (items) {
        var q = input.value;
        results = q.trim() ? C.searchRank(items, q, 10) : items.filter(function (i) { return i.kind === "Trang"; }).slice(0, 6);
        active = 0; draw();
      });
    }
    input.addEventListener("input", run);
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); active = Math.min(results.length - 1, active + 1); draw(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); active = Math.max(0, active - 1); draw(); }
      else if (e.key === "Enter" && results[active]) { e.preventDefault(); go(results[active]); }
    });
    run();
  };

  document.addEventListener("keydown", function (e) {
    var t = e.target, typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
    if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) { e.preventDefault(); DT.openSearch(); }
    else if (e.key === "/" && !typing && !document.querySelector(".modal-back")) { e.preventDefault(); DT.openSearch(); }
  });
})();
