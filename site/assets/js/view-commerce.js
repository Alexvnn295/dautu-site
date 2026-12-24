// Các trang thương mại: Theo dõi và cảnh báo, Bảng giá, Tài khoản, Liên hệ, Đối tác, Hỏi đáp; khối bản tin dùng chung.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, C = window.DTCommerce, A = DT.acct;

  function vnd(x) { return fmt.num(x, 0) + " ₫"; }
  function head(title, lede) { return el("header", {}, [el("h1", { text: title }), lede ? el("p", { class: "lede", text: lede }) : null]); }
  function cell(v) {
    if (v === true) return el("span", { class: "yes", "aria-label": "Có", text: "✓" });
    if (v === false) return el("span", { class: "no", "aria-label": "Không", text: "—" });
    return el("span", { text: v });
  }
  function rerender(root, view) {                     // vẽ lại trang hiện tại khi dữ liệu tài khoản đổi, nếu trang vẫn đang mở
    var fn = function () { if (root.isConnected) view().then(function (n) { root.replaceWith(n); root = n; }); };
    A.onViewChange(fn);
  }

  // ---------------------------------------------------------------- khối bản tin
  DT.newsletterBand = function (id) {
    return el("section", { class: "band", id: id || "newsletter" }, [
      el("div", { class: "band-text" }, [el("h2", { text: "Bản tin tuần: số liệu, không lời khuyên" }),
        el("p", { text: "Mỗi sáng thứ Hai: chỉ số, thanh khoản, khối ngoại, vàng và tỷ giá của tuần trước trong 2 phút đọc, kèm một bài kiến thức ngắn." })]),
      DT.signupForm("newsletter", { idSuffix: id || "band" })]);
  };

  // ---------------------------------------------------------------- Theo dõi và cảnh báo
  function quotaLine() {
    var l = A.limits();
    return el("div", { class: "quota" }, [
      el("span", {}, ["Theo dõi ", el("b", { class: "num", text: A.watch.length + "/" + l.watch })]),
      el("span", {}, ["Cảnh báo ", el("b", { class: "num", text: A.alerts.length + "/" + l.alerts })]),
      el("span", { class: "tag", text: "Gói " + (A.plan === "pro" ? "Pro" : "Miễn phí") }),
      el("span", { class: "muted small", text: "Lưu trên " + A.where() })]);
  }
  DT.watchToggle = function (sym) {                    // nút Theo dõi dùng ở bảng và trang chi tiết cổ phiếu
    var key = A.stockKey(sym), b = el("button", { type: "button", class: "btn quiet small star" });
    function draw() {
      var on = A.watch.some(function (w) { return w.key === key; });
      b.setAttribute("aria-pressed", String(on)); b.setAttribute("aria-label", (on ? "Bỏ theo dõi " : "Theo dõi ") + sym); b.textContent = on ? "★" : "☆";
    }
    b.addEventListener("click", function () { if (b.getAttribute("aria-pressed") === "true") A.removeWatch(key); else addWatch(key, sym); draw(); });
    A.ready.then(draw); draw();
    return b;
  };
  function addWatch(key, name) {
    var r = A.addWatch({ key: key, name: name });
    if (r.ok) DT.toast("Đã thêm " + name + " vào danh sách theo dõi");
    else if (r.reason === "limit") DT.proGate("Theo dõi hơn " + r.max + " mục");
  }
  function alertForm(q) {
    var op = DT.select("al-op-" + q.key, Object.keys(C.OPS).map(function (k) { return [k, C.OPS[k].label]; }), "below", function () {});
    var lv = el("input", { type: "number", step: "any", id: "al-lv-" + q.key, class: "inp", inputmode: "decimal", placeholder: fmt.num(q.value, q.digits), style: { width: "9em" } });
    var err = el("span", { class: "field-err", role: "alert" });
    var f = el("form", { class: "alert-form", novalidate: true }, [
      DT.field("Khi " + q.name, op), DT.field("Mức", lv),
      el("button", { type: "submit", class: "btn", text: "Đặt cảnh báo" }), err]);
    op.setAttribute("aria-label", "Điều kiện cảnh báo cho " + q.name);
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      if (lv.value === "" || !isFinite(+lv.value)) { err.textContent = "Nhập mức là một con số."; lv.focus(); return; }
      var r = A.addAlert({ key: q.key, op: op.value, level: +lv.value });
      if (!r.ok && r.reason === "limit") DT.proGate("Đặt hơn " + r.max + " cảnh báo");
      else DT.toast("Đã đặt cảnh báo");
    });
    return f;
  }
  function watchCard(w, quotes, hits) {
    var q = quotes[w.key], mine = A.alerts.filter(function (a) { return a.key === w.key; });
    var on = {}; hits.forEach(function (h) { on[h.alert.id] = true; });
    var rm = el("button", { type: "button", class: "btn quiet", text: "Bỏ theo dõi", "aria-label": "Bỏ theo dõi " + (q ? q.name : w.name), onclick: function () { A.removeWatch(w.key); } });
    var top = el("div", { class: "wc-top" }, [el("div", {}, [el("div", { class: "wc-kind small muted", text: q ? q.kind : "Chờ dữ liệu" }), el("h3", {}, q && q.href ? el("a", { href: q.href, text: q.name }) : (q ? q.name : w.name)), q && q.full ? el("div", { class: "small muted", text: q.full }) : null]), rm]);
    var kids = [top];
    if (q) {
      kids.push(el("div", { class: "wc-val" }, [el("span", { class: "val num", text: fmt.num(q.value, q.digits) }), el("span", { class: "muted small", text: " " + q.unit }),
        q.chg != null ? el("span", { class: "wc-chg" }, DT.delta(q.chg, 2)) : null]));
      if (q.spark && q.spark.length > 2) kids.push(DT.spark(q.spark));
      if (q.date) kids.push(el("div", { class: "small muted", text: "Số liệu ngày " + fmt.date(q.date) }));
      kids.push(el("ul", { class: "chips-list", "aria-label": "Cảnh báo của " + q.name }, mine.map(function (a) {
        return el("li", { class: "al-chip" + (on[a.id] ? " hit" : "") }, [on[a.id] ? el("b", { text: "Đang thoả · " }) : null, A.describe(a),
          el("button", { type: "button", class: "chip-x", "aria-label": "Xoá cảnh báo " + A.describe(a), html: "&times;", onclick: function () { A.removeAlert(a.id); } })]);
      })));
      var details = el("details", { class: "al-add" }, [el("summary", { text: "Thêm cảnh báo" }), alertForm(q)]);
      kids.push(details);
    } else kids.push(el("p", { class: "small muted", text: "Mục này sẽ có giá khi trang chạy dữ liệu tự động." }));
    return el("article", { class: "watch-card" + (mine.some(function (a) { return on[a.id]; }) ? " has-hit" : "") }, kids);
  }

  DT.views.watch = function () {
    function view() {
      var quotes = A.quotes(), hits = A.triggered(), root = el("section", { class: "view" });
      root.appendChild(head("Theo dõi và cảnh báo", "Ghim chỉ số, vàng, đô la và lãi suất bạn quan tâm; đặt ngưỡng để được báo ở biểu tượng chuông mỗi khi số liệu cuối ngày chạm mức."));
      root.appendChild(quotaLine());
      if (hits.length) root.appendChild(el("div", { class: "hit-banner", role: "status" }, [el("b", { text: hits.length + " cảnh báo đang thoả: " }),
        hits.map(function (h) { return A.describe(h.alert); }).join("; ") + "."]));
      var free = Object.keys(quotes).filter(function (k) { return !A.watch.some(function (w) { return w.key === k; }); });
      if (free.length) {
        var sel = DT.select("watch-add", free.map(function (k) { return [k, quotes[k].name + " · " + (quotes[k].full || quotes[k].kind)]; }), free[0], function () {});
        root.appendChild(el("form", { class: "controls add-row", onsubmit: function (e) { e.preventDefault(); addWatch(sel.value, quotes[sel.value].name); } },
          [DT.field("Thêm vào danh sách", sel), el("button", { type: "submit", class: "btn primary", text: "Theo dõi" })]));
      }
      if (!A.watch.length) {
        root.appendChild(el("div", { class: "empty-cta" }, [el("h2", { class: "h3", text: "Danh sách đang trống" }),
          el("p", { class: "muted", text: "Bắt đầu với những mục nhiều người theo dõi nhất:" }),
          el("div", { class: "row" }, ["VNINDEX", "GOLD_SJC", "USD"].filter(function (k) { return quotes[k]; }).map(function (k) {
            return el("button", { type: "button", class: "btn", text: "+ " + quotes[k].name, onclick: function () { addWatch(k, quotes[k].name); } });
          }))]));
      } else {
        root.appendChild(el("div", { class: "watch-grid" }, A.watch.map(function (w) { return watchCard(w, quotes, hits); })));
      }
      root.appendChild(el("p", { class: "note", style: { "margin-top": "16px" }, text: "Cảnh báo so với số liệu cuối ngày mỗi khi bạn mở trang, chưa gửi email hay thông báo đẩy. Đây là công cụ theo dõi do bạn tự đặt ngưỡng, không phải tín hiệu giao dịch." }));
      return Promise.resolve(root);
    }
    return A.ready.then(view).then(function (n) { rerender(n, view); return n; });
  };

  // ---------------------------------------------------------------- Bảng giá
  DT.views.pricing = function () {
    return DT.load("commerce").then(function (c) {
      var root = el("section", { class: "view pricing" }), interval = "month";
      root.appendChild(el("header", { class: "center-head" }, [el("h1", { text: "Một gói miễn phí đủ dùng. Pro khi bạn cần nhiều hơn." }),
        el("p", { class: "lede", text: "Pro mở rộng giới hạn công cụ: theo dõi, cảnh báo, tải số liệu. Gói nào cũng không có khuyến nghị mua bán và không hứa hẹn lợi nhuận." })]));
      var pro = c.plans.filter(function (p) { return p.key === "pro"; })[0];
      var save = pro && pro.price_month ? Math.round((1 - pro.price_year / (12 * pro.price_month)) * 100) : 0;
      var cards = el("div", { class: "plan-grid" });
      var toggle = el("div", { class: "billing", role: "group", "aria-label": "Kỳ thanh toán" }, [["month", "Theo tháng"], ["year", "Theo năm" + (save > 0 ? " · tiết kiệm " + save + "%" : "")]].map(function (o) {
        return el("button", { type: "button", class: "chip", "aria-pressed": String(o[0] === interval), "data-int": o[0], text: o[1], onclick: function () {
          interval = o[0]; toggle.querySelectorAll("button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-int") === interval)); }); drawCards();
        } });
      }));
      function drawCards() {
        cards.replaceChildren.apply(cards, c.plans.map(function (p, i) {
          var price = interval === "month" ? p.price_month : p.price_year;
          var priceNode = price == null ? el("div", { class: "price" }, el("b", { text: "Theo thoả thuận" })) : price === 0 ? el("div", { class: "price" }, [el("b", { text: "0 ₫" }), el("span", { text: " mãi mãi" })]) :
            el("div", { class: "price" }, [el("b", { class: "num", text: vnd(price) }), el("span", { text: interval === "month" ? " /tháng" : " /năm" })]);
          // Gói đầu: các tính năng chính. Gói sau: "Mọi thứ trong gói trước, cộng" và chỉ liệt kê phần khác gói trước.
          var list = i === 0 ? c.features.filter(function (f) { return f.values[0] !== false; }).slice(0, 6) :
            c.features.filter(function (f) { return f.values[i] !== false && f.values[i] !== f.values[i - 1]; }).slice(0, 6);
          var feats = list.map(function (f) {
            var v = f.values[i]; return el("li", {}, [el("span", { class: "yes", "aria-hidden": "true", text: "✓" }), f.name + (typeof v === "string" ? ": " + v.toLowerCase() : "")]);
          });
          if (i > 0) feats.unshift(el("li", { class: "plus", text: "Mọi thứ trong gói " + c.plans[i - 1].name + ", cộng:" }));
          var cta = p.key === "free" ? el("a", { class: "btn", href: p.href, text: p.cta }) : p.key === "pro" ?
            el("button", { type: "button", class: "btn primary", id: "plan-pro-cta", text: A.status("waitlist") ? "Bạn đã ở danh sách chờ" : p.cta, onclick: function () { DT.waitlistDialog(interval); } }) :
            el("a", { class: "btn", href: p.href || "#lien-he-doi-tac", text: p.cta });
          return el("article", { class: "plan" + (p.featured ? " featured" : ""), "data-plan": p.key }, [
            el("div", { class: "plan-top" }, [el("h2", { text: p.name }), p.key === "pro" ? el("span", { class: "tag", text: "Danh sách chờ" }) : p.key === A.plan ? el("span", { class: "tag", text: "Đang dùng" }) : null]),
            priceNode, p.key === "pro" && price ? el("p", { class: "small muted", text: "Giá dự kiến khi mở" + (interval === "year" ? ", tương đương " + vnd(Math.round(price / 12 / 1000) * 1000) + "/tháng" : "") }) : el("p", { class: "small muted", html: "&nbsp;" }),
            el("p", { class: "plan-blurb", text: p.blurb }), cta, el("ul", { class: "plan-feats" }, feats)]);
        }));
      }
      drawCards();
      root.appendChild(toggle);
      root.appendChild(cards);
      root.appendChild(el("p", { class: "note center", text: c.launch_note }));
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "So sánh chi tiết" }),
        el("div", { class: "boxed compare", tabindex: "0", role: "group", "aria-label": "Bảng so sánh các gói, cuộn được bằng bàn phím" }, el("table", { class: "tbl" }, [
          el("thead", {}, el("tr", {}, [el("th", { class: "l", scope: "col", text: "Tính năng" })].concat(c.plans.map(function (p) { return el("th", { scope: "col", text: p.name }); })))),
          el("tbody", {}, c.features.map(function (f) { return el("tr", {}, [el("th", { class: "l", scope: "row", text: f.name })].concat(f.values.map(function (v) { return el("td", {}, cell(v)); }))); }))]))]));
      var faq = (c.faq || []).filter(function (f) { return f.group === "Gói Pro" || f.group === "Dịch vụ"; }).slice(0, 5);
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Câu hỏi về gói" }), faqList(faq), el("p", {}, el("a", { href: "#hoi-dap", text: "Xem tất cả câu hỏi" }))]));
      return root;
    });
  };

  function faqList(items, openIdx) {
    return el("div", { class: "faq" }, items.map(function (f, i) {
      return el("details", { open: openIdx === i, id: "faq-" + i }, [el("summary", { text: f.q }), el("p", { text: f.a })]);
    }));
  }

  // ---------------------------------------------------------------- Hỏi đáp
  DT.views.faq = function () {
    return DT.load("commerce").then(function (c) {
      var open = null;
      try { open = sessionStorage.getItem("faq.open"); sessionStorage.removeItem("faq.open"); } catch (e) { /* bỏ qua */ }
      var root = el("section", { class: "view" });
      root.appendChild(head("Câu hỏi thường gặp", "Về số liệu, gói Pro, tài khoản và hợp tác. Không thấy câu trả lời? Gửi câu hỏi ở trang Liên hệ."));
      var groups = [];
      (c.faq || []).forEach(function (f, i) { var g = groups.filter(function (x) { return x.name === f.group; })[0]; if (!g) groups.push(g = { name: f.group, items: [] }); g.items.push([f, i]); });
      groups.forEach(function (g) {
        root.appendChild(el("section", { class: "sec" }, [el("h2", { text: g.name }), el("div", { class: "faq" }, g.items.map(function (p) {
          return el("details", { open: String(p[1]) === open, id: "faq-" + p[1] }, [el("summary", { text: p[0].q }), el("p", { text: p[0].a })]);
        }))]));
      });
      root.appendChild(el("p", { class: "sec" }, [el("a", { class: "btn", href: "#lien-he", text: "Gửi câu hỏi khác" })]));
      if (open != null) setTimeout(function () { var d = document.getElementById("faq-" + open); if (d) d.scrollIntoView({ block: "center" }); }, 50);
      return root;
    });
  };

  // ---------------------------------------------------------------- Tài khoản
  DT.views.account = function () {
    function view() {
      var root = el("section", { class: "view" }), l = A.limits();
      var claude = A.mode === "claude";
      root.appendChild(head(claude ? "Tài khoản" + (A.user.name ? " của " + A.user.name : "") : "Tài khoản",
        claude ? "Bạn đang dùng trang trong Claude: danh sách theo dõi, cảnh báo và đăng ký gắn với tài khoản Claude của bạn." :
          "Bạn đang dùng trang không cần đăng nhập. Danh sách theo dõi, cảnh báo và danh mục được lưu ngay trên trình duyệt này; đổi máy hoặc xoá dữ liệu trình duyệt thì mất."));
      var grid = el("div", { class: "acct-grid" });
      grid.appendChild(el("div", { class: "panel" }, [el("h2", { class: "h3", text: "Gói hiện tại" }), el("p", { class: "big", text: A.plan === "pro" ? "Pro" : "Miễn phí" }),
        el("div", { class: "usage" }, [usage("Theo dõi", A.watch.length, l.watch), usage("Cảnh báo", A.alerts.length, l.alerts)]),
        el("a", { class: "btn primary", href: "#bang-gia", text: "Xem gói Pro" })]));
      grid.appendChild(subPanel("waitlist", "Danh sách chờ Pro", "Được báo khi gói Pro mở, kèm giá chính thức."));
      grid.appendChild(subPanel("newsletter", "Bản tin tuần", "Tóm tắt số liệu tuần, gửi sáng thứ Hai."));
      root.appendChild(grid);
      if (claude && A.localLeft()) root.appendChild(el("div", { class: "panel", style: { "margin-top": "16px" } }, [el("h2", { class: "h3", text: "Dữ liệu trên trình duyệt này" }),
        el("p", { text: "Trình duyệt đang giữ " + A.localLeft() + " mục theo dõi hoặc cảnh báo từ lúc bạn dùng không đăng nhập." }),
        el("button", { type: "button", class: "btn", text: "Chuyển vào tài khoản", onclick: function () { A.importLocal().then(function () { DT.toast("Đã chuyển vào tài khoản"); }); } })]));
      var io = el("textarea", { class: "inp", rows: "4", id: "acct-export", "aria-label": "Dữ liệu của bạn dạng JSON", style: { width: "100%", "font-size": "13px" }, readonly: true });
      var armed = null, wipe = el("button", { type: "button", class: "btn quiet danger", id: "acct-wipe", text: "Xoá dữ liệu của tôi", onclick: function () {
        if (!armed) { wipe.textContent = "Bấm lần nữa để xoá hết"; armed = setTimeout(function () { armed = null; wipe.textContent = "Xoá dữ liệu của tôi"; }, 4000); return; }
        clearTimeout(armed); armed = null;
        A.wipe().then(function () { DT.toast("Đã xoá dữ liệu của bạn"); });
      } });
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Dữ liệu của bạn" }),
        el("p", { class: "lede", style: { "margin-bottom": "10px" }, text: "Xuất toàn bộ danh sách theo dõi, cảnh báo và danh mục để lưu riêng, hoặc xoá hẳn." }),
        el("div", { class: "row" }, [el("button", { type: "button", class: "btn", id: "acct-export-btn", text: "Xuất dữ liệu", onclick: function () { io.value = A.exportData(); io.hidden = false; io.select(); } }), wipe]), io]));
      io.hidden = true;
      if (claude && A.isOwner) root.appendChild(adminPanel());
      if (!claude) root.appendChild(el("p", { class: "note", style: { "margin-top": "16px" }, text: "Đăng nhập bằng email sẽ mở cùng gói Pro. Đến lúc đó, bạn chuyển được dữ liệu trên trình duyệt vào tài khoản bằng một nút bấm." }));
      return Promise.resolve(root);
    }
    function usage(label, used, max) {
      var pct = max ? Math.min(100, used / max * 100) : 0;
      return el("div", { class: "use-row" }, [el("div", { class: "row small", style: { "justify-content": "space-between" } }, [el("span", { text: label }), el("b", { class: "num", text: used + "/" + max })]),
        el("div", { class: "meter", role: "img", "aria-label": label + " " + used + " trên " + max }, el("i", { style: { width: pct + "%" } }))]);
    }
    function subPanel(kind, title, text) {
      var st = A.status(kind);
      return el("div", { class: "panel", "data-kind": kind }, [el("h2", { class: "h3", text: title }), el("p", { class: "muted small", text: text }),
        st ? el("div", {}, [el("p", { class: "ok-note", text: "Đã đăng ký ngày " + fmt.date((st.at || "").slice(0, 10)) + (st.interval ? " · kỳ " + (st.interval === "year" ? "năm" : "tháng") : "") + "." }),
          el("button", { type: "button", class: "btn quiet", text: "Rút tên", onclick: function () { A.withdraw(kind).then(function () { DT.toast("Đã rút tên"); }); } })]) :
          DT.signupForm(kind, { idSuffix: "acct" })]);
    }
    function adminPanel() {
      var box = el("section", { class: "sec admin", id: "admin" }, [el("h2", { text: "Quản trị (chỉ chủ trang thấy)" }), el("p", { class: "muted", text: "Đang tải đăng ký…" })]);
      A.adminRead().then(function (d) {
        if (!d) return;
        var tiles = el("div", { class: "tiles" }, [DT.tile("Danh sách chờ Pro", String(d.waitlist.length)), DT.tile("Đăng ký bản tin", String(d.newsletter.length)),
          DT.tile("Người gửi liên hệ", String(d.messages.length))]);
        var msgs = [];
        d.messages.forEach(function (m) { (m.items || []).forEach(function (it) { msgs.push(it); }); });
        msgs.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
        DT.fill(box, [el("h2", { text: "Quản trị (chỉ chủ trang thấy)" }), tiles,
          d.waitlist.length ? el("div", { style: { "margin-top": "12px" } }, DT.plainTable({ head: ["Ngày", "Kỳ", "Email"], rows: d.waitlist.map(function (w) { return [fmt.date(String(w.at).slice(0, 10)), w.interval === "year" ? "Năm" : "Tháng", w.email || "—"]; }) })) : null,
          msgs.length ? el("div", { style: { "margin-top": "12px" } }, DT.plainTable({ text: true, head: ["Ngày", "Chủ đề", "Nội dung", "Email"], rows: msgs.slice(0, 50).map(function (m) { return [fmt.date(String(m.at).slice(0, 10)), m.topic, m.text, m.email || "—"]; }) })) : null,
          el("p", { class: "note", text: "Email do người dùng tự điền. Chỉ dùng để báo tin về trang, không chia sẻ cho bên khác." })]);
      });
      return box;
    }
    return A.ready.then(view).then(function (n) { rerender(n, view); return n; });
  };

  // ---------------------------------------------------------------- Liên hệ
  var TOPICS = ["Góp ý", "Báo lỗi số liệu", "Hợp tác và đối tác", "Tài trợ, quảng cáo", "Gói Pro", "Khác"];
  DT.views.contact = function (preset) {
    return A.ready.then(function () {
      var root = el("section", { class: "view" });
      root.appendChild(head("Liên hệ", "Góp ý, báo lỗi số liệu, hợp tác hay hỏi về gói Pro: điền mẫu dưới đây."));
      var site = (DT.meta && DT.meta.site) || {};
      var name = el("input", { type: "text", id: "ct-name", autocomplete: "name", maxlength: "80" });
      var email = el("input", { type: "email", id: "ct-email", autocomplete: "email", inputmode: "email" });
      var topic = DT.select("ct-topic", TOPICS.map(function (t) { return [t, t]; }), preset || TOPICS[0], function () {});
      var msg = el("textarea", { id: "ct-msg", class: "inp", rows: "6", maxlength: "3000" });
      var count = el("span", { class: "small muted", text: "0/3.000" });
      msg.addEventListener("input", function () { count.textContent = fmt.num(msg.value.length) + "/3.000"; });
      var err = el("p", { class: "field-err", role: "alert" }), btn = el("button", { type: "submit", class: "btn primary", text: "Gửi" });
      var form = el("form", { class: "contact-form", novalidate: true }, [
        el("div", { class: "row two" }, [el("label", { class: "field", for: "ct-name" }, ["Tên của bạn (không bắt buộc)", name]),
          el("label", { class: "field", for: "ct-email" }, [A.needEmail() ? "Email để trả lời" : "Email (không bắt buộc)", email])]),
        el("label", { class: "field", for: "ct-topic" }, ["Chủ đề", topic]),
        el("label", { class: "field", for: "ct-msg" }, ["Nội dung", msg]), count, el("div", { class: "row" }, [btn]), err]);
      var out = el("div");
      form.addEventListener("submit", function (e) {
        e.preventDefault(); err.textContent = ""; btn.disabled = true;
        A.submit("contact", { name: name.value.trim(), email: email.value.trim(), topic: topic.value, message: msg.value }).then(function (r) {
          btn.disabled = false;
          if (r.ok) { form.hidden = true; DT.fill(out, [el("p", { class: "ok-note", role: "status", text: r.text }), r.href ? el("a", { class: "btn primary", href: r.href, text: "Mở thư đã điền sẵn" }) : null,
            el("button", { type: "button", class: "btn quiet", text: "Gửi tin khác", onclick: function () { msg.value = ""; form.hidden = false; out.replaceChildren(); } })]); return; }
          var x = r.errors || {}; err.textContent = x.message || x.email || x.topic || x.form || "Chưa gửi được.";
          (x.message ? msg : x.email ? email : null || msg).focus();
        });
      });
      var side = el("div", { class: "panel" }, [el("h2", { class: "h3", text: "Kênh khác" }), el("ul", { class: "plain-list" }, [
        site.contact ? el("li", {}, ["Email: ", el("a", { href: "mailto:" + site.contact, text: site.contact })]) : null,
        site.repo ? el("li", {}, ["Báo lỗi công khai: ", el("a", { href: site.repo + "/issues", rel: "noopener", text: "mục Issues trên GitHub" })]) : null,
        site.owner ? el("li", {}, ["Website tác giả: ", el("a", { href: site.owner.url, rel: "noopener", text: site.owner.url.replace("https://", "") })]) : null].concat(
        (site.socials || []).map(function (x) { return el("li", {}, [x.name + ": ", el("a", { href: x.url, rel: "noopener", text: x.label })]); }), [
        el("li", {}, [el("a", { href: "#hoi-dap", text: "Câu hỏi thường gặp" })])])),
        el("p", { class: "small muted", text: "Trang không trả lời câu hỏi kiểu nên mua mã nào; những câu hỏi về cách tính, nguồn số liệu, lỗi hiển thị luôn được đọc." })]);
      root.appendChild(el("div", { class: "grid2" }, [el("div", {}, [form, out]), side]));
      return root;
    });
  };

  // ---------------------------------------------------------------- Đối tác
  DT.views.partners = function () {
    return DT.load("commerce").then(function (c) {
      var root = el("section", { class: "view" });
      root.appendChild(head("Đối tác và hợp tác", "Cùng làm số liệu đầu tư dễ hiểu hơn cho người Việt: nhúng bảng số liệu, hợp tác nội dung, tài trợ bản tin, lớp học."));
      root.appendChild(el("div", { class: "feature-grid" }, (c.partners || []).map(function (p) {
        return el("article", { class: "feature" }, [el("h2", { class: "h3", text: p.title }), el("p", { class: "muted", text: p.text })]);
      })));
      var aff = (DT.meta && DT.meta.affiliates) || [];
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Nguyên tắc hợp tác" }), el("ul", { class: "prose" }, [
        el("li", { text: "Nội dung tài trợ và liên kết giới thiệu luôn gắn nhãn, đặt tách khỏi bảng số liệu." }),
        el("li", { text: "Không nhận đăng bài khuyến nghị mua bán, không quảng bá sản phẩm hứa lợi nhuận." }),
        el("li", { text: "Số liệu và cách tính không thay đổi theo đối tác." }),
        el("li", { text: aff.length ? "Đối tác hiện có: " + aff.map(function (a) { return a.name; }).join(", ") + "." : "Hiện chưa có đối tác hay liên kết giới thiệu nào; khi có sẽ được công bố tại đây." })])]));
      root.appendChild(el("p", { class: "sec" }, el("a", { class: "btn primary", href: "#lien-he-doi-tac", text: "Đề xuất hợp tác" })));
      return root;
    });
  };
})();
