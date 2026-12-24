// Tài khoản và dữ liệu người dùng: danh sách theo dõi, cảnh báo, danh sách chờ Pro, bản tin, liên hệ.
// Hai cách lưu, chọn tự động:
//  - "claude": trang mở trong Claude (Artifact) có quyền user + db → dữ liệu gắn với tài khoản Claude của người xem;
//    đăng ký danh sách chờ, bản tin, liên hệ ghi vào kho dữ liệu của trang (chỉ chủ trang đọc được).
//  - "local": website công khai → lưu trên trình duyệt; biểu mẫu gửi tới forms_endpoint nếu đã cấu hình, nếu không thì
//    mở thư điện tử tới địa chỉ liên hệ, hoặc nói rõ là chưa nhận đăng ký trực tuyến. Không giả vờ đã gửi.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, C = window.DTCommerce;
  var KEYS = { watch: "acct.watch", alerts: "acct.alerts", forms: "acct.forms" };
  var COLL = { waitlist: "waitlist", newsletter: "newsletter", contact: "messages" };

  var A = DT.acct = {
    mode: "local", user: null, isOwner: false, plan: "free",
    watch: DT.store.get(KEYS.watch, []), alerts: DT.store.get(KEYS.alerts, []), forms: DT.store.get(KEYS.forms, {}),
    commerce: null, market: null, listeners: [], viewListeners: [], db: null, userApi: null
  };
  function clean(list) { return Array.isArray(list) ? list.filter(function (x) { return x && typeof x === "object" && typeof x.key === "string"; }).slice(0, 200) : []; }
  A.watch = clean(A.watch); A.alerts = clean(A.alerts);
  if (!A.forms || typeof A.forms !== "object") A.forms = {};

  A.onChange = function (fn) { A.listeners.push(fn); };
  A.onViewChange = function (fn) { A.viewListeners.push(fn); };          // xoá khi chuyển trang (main.js)
  function emit() { A.listeners.concat(A.viewListeners).forEach(function (fn) { try { fn(); } catch (e) { /* bỏ qua */ } }); }
  A.limits = function () { var l = A.commerce && A.commerce.limits; return (l && l[A.plan]) || { watch: 5, alerts: 3, compare: 4 }; };
  A.where = function () { return A.mode === "claude" ? "tài khoản Claude của bạn" : "trình duyệt này"; };

  // ---- Lưu trữ: ghi tuần tự từng tài liệu để không đè lẫn nhau --------------------------
  var chains = {};
  function remoteSet(path, obj) {
    chains[path] = (chains[path] || Promise.resolve()).then(function () { return A.db.doc(path).set(obj); });
    return chains[path];
  }
  function save(kind) {
    var list = kind === "watch" ? A.watch : A.alerts;
    if (A.mode === "claude") {
      return remoteSet("data/users/" + A.user.id + "/" + kind, { items: list, at: new Date().toISOString() })
        .catch(function () { DT.toast("Chưa lưu được vào tài khoản. Thử lại sau ít phút."); });
    }
    if (!DT.store.set(KEYS[kind], list)) DT.toast("Trình duyệt không cho lưu dữ liệu; thay đổi sẽ mất khi đóng trang.");
    return Promise.resolve();
  }

  A.addWatch = function (item) {
    var q = C.quota(A.watch, A.limits(), "watch");
    if (!q.ok) return { ok: false, reason: "limit", max: q.max };
    if (A.watch.some(function (w) { return w.key === item.key; })) return { ok: false, reason: "dup" };
    A.watch.push({ key: item.key, name: item.name, at: new Date().toISOString() });
    save("watch"); emit();
    return { ok: true };
  };
  A.removeWatch = function (key) {
    A.watch = A.watch.filter(function (w) { return w.key !== key; });
    A.alerts = A.alerts.filter(function (a) { return a.key !== key; });
    save("watch"); save("alerts"); emit();
  };
  A.addAlert = function (a) {
    var q = C.quota(A.alerts, A.limits(), "alerts");
    if (!q.ok) return { ok: false, reason: "limit", max: q.max };
    A.alerts.push({ id: C.uid(), key: a.key, op: a.op, level: +a.level, at: new Date().toISOString() });
    save("alerts"); emit();
    return { ok: true };
  };
  A.removeAlert = function (id) { A.alerts = A.alerts.filter(function (a) { return a.id !== id; }); save("alerts"); emit(); };

  // ---- Giá cuối ngày cho theo dõi/cảnh báo/tìm kiếm ----------------------------------------
  A.setMarket = function (market) { A.market = market; emit(); };
  A.stockKey = function (sym) { return "CP_" + sym; };
  A.setStocks = function (rows) { A.stocks = rows || []; emit(); };
  A.quotes = function () {
    var m = A.market || {}, b = m.board, out = {}, sess = (b && b.sessions) || [];
    var COL = { VNINDEX: "vnindex", VN30: "vn30", HNX: "hnx", UPCOM: "upcom" };
    ((b && b.indices) || m.indices || []).forEach(function (ix) {
      out[ix.key] = { key: ix.key, name: ix.name, kind: "Chỉ số", value: ix.last, chg: ix.chg_1d, date: (b && b.asof) || ix.date, unit: "điểm", digits: 2,
        spark: sess.filter(function (r) { return r[COL[ix.key]] != null; }).map(function (r) { return r[COL[ix.key]]; }) };
    });
    var s = (b && b.spot) || m.spot || {};
    if (s.gold) out.GOLD_SJC = { key: "GOLD_SJC", name: s.gold.name || "Vàng miếng SJC", kind: "Vàng", value: s.gold.sell / 1e6, digits: 1,
      chg: s.gold.chg_1d ? s.gold.chg_1d / (s.gold.sell - s.gold.chg_1d) : 0, date: b && b.asof, unit: "triệu/lượng" };
    if (s.gold_world) out.GOLD_WORLD = { key: "GOLD_WORLD", name: "Vàng thế giới", kind: "Vàng", value: s.gold_world.usd_oz, digits: 0,
      chg: s.gold_world.chg_1d ? s.gold_world.chg_1d / (s.gold_world.usd_oz - s.gold_world.chg_1d) : null, date: s.gold_world.date, unit: "USD/ounce" };
    if (s.usd) out.USD = { key: "USD", name: "Đô la Mỹ (giá bán)", kind: "Ngoại tệ", value: s.usd.sell, chg: null, digits: 0, date: s.usd.date || (b && b.asof), unit: "₫" };
    if (s.deposit) out.DEPOSIT = { key: "DEPOSIT", name: "Lãi suất tiền gửi 12 tháng", kind: "Lãi suất", value: s.deposit.rate_12m, chg: null, digits: 1, unit: "%/năm" };
    (A.stocks || []).forEach(function (r) {
      out[A.stockKey(r.symbol)] = { key: A.stockKey(r.symbol), name: r.symbol, kind: "Cổ phiếu", full: r.name, value: r.price, chg: r.chg_1d, digits: 0, date: r.date, unit: "₫",
        spark: r.spark, href: "#co-phieu-" + r.symbol };
    });
    return out;
  };
  A.triggered = function () { return C.evalAlerts(A.alerts, A.quotes()); };
  A.describe = function (a) {
    var q = A.quotes()[a.key], unit = a.op === "up" || a.op === "down" ? "%" : (q ? " " + q.unit : "");
    return (q ? q.name : a.key) + " " + C.OPS[a.op].label.replace(" (%)", "") + " " + fmt.num(a.level, a.op === "up" || a.op === "down" ? 1 : (q ? q.digits : 2)) + unit;
  };

  // ---- Biểu mẫu: danh sách chờ, bản tin, liên hệ ------------------------------------------
  // Chỉ bắt buộc email khi gửi tới máy chủ nhận biểu mẫu (cần địa chỉ để báo tin hoặc trả lời).
  A.needEmail = function () { return A.mode !== "claude" && !!(DT.meta && DT.meta.forms_endpoint); };
  A.status = function (kind) { return A.forms[kind] || null; };
  function remember(kind, rec) { A.forms[kind] = rec; if (A.mode !== "claude") DT.store.set(KEYS.forms, A.forms); emit(); }

  // Trả {ok, via, text}. via: claude | endpoint | mail | none.
  A.submit = function (kind, data) {
    var errs = C.validateForm(kind, data, A.needEmail());
    if (Object.keys(errs).length) return Promise.resolve({ ok: false, errors: errs });
    var at = new Date().toISOString(), rec = { at: at, interval: data.interval || null, email: data.email ? "có" : "", topic: data.topic || null };
    if (A.mode === "claude") {
      var path = COLL[kind] + "/" + A.user.id, body;
      if (kind === "contact") {
        var prev = (A.forms.contact && A.forms.contact.items) || [];
        body = { items: prev.concat([{ topic: data.topic, text: String(data.message).slice(0, 3000), email: data.email || "", at: at }]).slice(-20), at: at };
      } else body = { email: data.email || "", interval: data.interval || null, at: at };
      return remoteSet(path, body).then(function () {
        remember(kind, kind === "contact" ? { at: at, items: body.items } : rec);
        return { ok: true, via: "claude", text: kind === "contact" ? "Đã gửi. Chủ trang sẽ đọc trong mục quản trị." : "Đã ghi nhận trong tài khoản của bạn." };
      }, function () { return { ok: false, errors: { form: "Chưa gửi được. Tài khoản của bạn có thể chưa có quyền ghi; thử lại sau hoặc dùng trang Liên hệ." } }; });
    }
    var ep = DT.meta && DT.meta.forms_endpoint;
    if (ep && /^https:\/\//.test(ep)) {
      return fetch(ep, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ kind: kind, email: data.email || "", interval: data.interval || "", topic: data.topic || "", message: data.message || "", name: data.name || "", at: at }) })
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          remember(kind, rec);
          return { ok: true, via: "endpoint", text: kind === "contact" ? "Đã gửi. Cảm ơn bạn." : "Đã ghi nhận. Bạn sẽ nhận email khi có tin." };
        })
        .catch(function () { return { ok: false, errors: { form: "Máy chủ nhận biểu mẫu không phản hồi. Thử lại sau ít phút." } }; });
    }
    var to = DT.meta && DT.meta.site && DT.meta.site.contact;
    if (to) {
      var subj = { waitlist: "Đăng ký danh sách chờ Pro", newsletter: "Đăng ký bản tin", contact: "Liên hệ: " + (data.topic || "") }[kind];
      var lines = kind === "contact" ? [data.message, "", data.name ? "Tên: " + data.name : "", data.email ? "Email: " + data.email : ""] :
        ["Tôi muốn " + (kind === "waitlist" ? "vào danh sách chờ gói Pro (" + (data.interval === "year" ? "theo năm" : "theo tháng") + ")" : "nhận bản tin tuần") + ".", data.email ? "Email: " + data.email : ""];
      remember(kind, Object.assign({}, rec, { via: "mail" }));
      return Promise.resolve({ ok: true, via: "mail", href: "mailto:" + to + "?subject=" + encodeURIComponent(subj) + "&body=" + encodeURIComponent(lines.join("\n")),
        text: "Ứng dụng thư của bạn sẽ mở với nội dung đã điền sẵn. Đăng ký hoàn tất khi bạn bấm gửi thư đó." });
    }
    return Promise.resolve({ ok: false, via: "none", errors: { form: "Trang đang chạy bản xem trước và chưa mở nhận đăng ký trực tuyến. Khi mở, nút này sẽ gửi đăng ký của bạn." } });
  };
  A.withdraw = function (kind) {
    var done = function () { delete A.forms[kind]; if (A.mode !== "claude") DT.store.set(KEYS.forms, A.forms); emit(); };
    if (A.mode === "claude") return A.db.doc(COLL[kind] + "/" + A.user.id).delete().then(done);
    done();
    return Promise.resolve();
  };
  A.exportData = function () {
    return JSON.stringify({ app: "dautu-site", exported: new Date().toISOString(), watch: A.watch, alerts: A.alerts,
      portfolio: DT.store.get("dautu.portfolio.v1", null) }, null, 1);
  };
  A.wipe = function () {
    A.watch = []; A.alerts = [];
    var jobs = [save("watch"), save("alerts")];
    Object.keys(A.forms).forEach(function (k) { jobs.push(A.withdraw(k)); });
    try { localStorage.removeItem("dautu.portfolio.v1"); } catch (e) { /* bỏ qua */ }
    emit();
    return Promise.all(jobs);
  };
  // Chuyển dữ liệu đang lưu trên trình duyệt vào tài khoản Claude (chỉ khi người dùng bấm).
  A.localLeft = function () { return clean(DT.store.get(KEYS.watch, [])).length + clean(DT.store.get(KEYS.alerts, [])).length; };
  A.importLocal = function () {
    var w = clean(DT.store.get(KEYS.watch, [])), al = clean(DT.store.get(KEYS.alerts, [])), max = A.limits();
    w.forEach(function (x) { if (A.watch.length < max.watch && !A.watch.some(function (y) { return y.key === x.key; })) A.watch.push(x); });
    al.forEach(function (x) { if (A.alerts.length < max.alerts) A.alerts.push(x); });
    return Promise.all([save("watch"), save("alerts")]).then(function () {
      DT.store.set(KEYS.watch, []); DT.store.set(KEYS.alerts, []); emit();
    });
  };

  // Quản trị (chỉ chủ trang, chế độ Claude): đọc danh sách chờ, bản tin, tin nhắn.
  A.adminRead = function () {
    if (A.mode !== "claude" || !A.isOwner) return Promise.resolve(null);
    function all(c) { return A.db.collection(c).get().then(function (s) { return s.docs.map(function (d) { return Object.assign({ id: d.id }, d.data()); }); }, function () { return []; }); }
    return Promise.all([all("waitlist"), all("newsletter"), all("messages")]).then(function (r) { return { waitlist: r[0], newsletter: r[1], messages: r[2] }; });
  };

  // ---- Kết nối tài khoản Claude (nếu có) ---------------------------------------------------
  function withTimeout(p, ms) { return Promise.race([p, new Promise(function (res) { setTimeout(function () { res(null); }, ms); })]); }
  function readDoc(path) { return A.db.doc(path).get().then(function (s) { return s.exists ? s.data() : null; }); }
  A.ready = Promise.resolve().then(function () {
    if (!window.claude || typeof window.claude.use !== "function") return;
    return withTimeout(Promise.all([window.claude.use("user"), window.claude.use("db")]), 15000).then(function (r) {
      if (!r || !r[0] || !r[1]) return;
      var u = r[0], db = r[1];
      return Promise.all([u.id ? u.id() : null, u.isOwner ? u.isOwner() : false]).then(function (x) {
        if (!x[0]) return;
        A.userApi = u; A.db = db;
        var id = x[0];
        return Promise.all([readDoc("data/users/" + id + "/watch"), readDoc("data/users/" + id + "/alerts"),
          readDoc("waitlist/" + id), readDoc("newsletter/" + id), readDoc("messages/" + id), u.profiles ? u.profiles([id]) : {}])
          .then(function (d) {
            A.mode = "claude"; A.isOwner = !!x[1];
            A.user = { id: id, name: (d[5] && d[5][id] && d[5][id].name) || "" };
            A.watch = clean(d[0] && d[0].items); A.alerts = clean(d[1] && d[1].items);
            A.forms = {};
            if (d[2]) A.forms.waitlist = { at: d[2].at, interval: d[2].interval, email: d[2].email ? "có" : "" };
            if (d[3]) A.forms.newsletter = { at: d[3].at, email: d[3].email ? "có" : "" };
            if (d[4]) A.forms.contact = { at: d[4].at, items: d[4].items || [] };
            emit();
          });
      });
    });
  }).catch(function () { /* không có tài khoản: dùng lưu trữ trên trình duyệt */ });

  // ---- Thành phần giao diện dùng chung: hộp thoại, thông báo nhanh ---------------------------
  var lastFocus = null;
  DT.modal = function (title, body, opts) {
    opts = opts || {};
    lastFocus = document.activeElement;
    var closeBtn = el("button", { type: "button", class: "icon-btn modal-x", "aria-label": "Đóng", html: "&times;" });
    var box = el("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "modal-title" }, [
      el("div", { class: "modal-head" }, [el("h2", { id: "modal-title", text: title }), closeBtn]), body]);
    var back = el("div", { class: "modal-back" }, box);
    function close() { back.remove(); document.removeEventListener("keydown", onKey, true); if (lastFocus && lastFocus.focus) lastFocus.focus(); if (opts.onClose) opts.onClose(); }
    function onKey(e) {
      if (e.key === "Escape") { e.preventDefault(); close(); }
      if (e.key === "Tab") {
        var f = box.querySelectorAll("button, a[href], input, select, textarea, [tabindex]:not([tabindex='-1'])");
        f = Array.prototype.filter.call(f, function (n) { return !n.disabled && n.offsetParent !== null; });
        if (!f.length) return;
        if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
        else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
      }
    }
    closeBtn.addEventListener("click", close);
    back.addEventListener("mousedown", function (e) { if (e.target === back) close(); });
    document.addEventListener("keydown", onKey, true);
    document.body.appendChild(back);
    var first = box.querySelector(opts.focus || "input, select, textarea, button:not(.modal-x)");
    (first || closeBtn).focus();
    return { close: close, box: box };
  };
  DT.toast = function (text) {
    var host = document.getElementById("toasts") || document.body.appendChild(el("div", { id: "toasts", class: "toasts", role: "status", "aria-live": "polite" }));
    var t = el("div", { class: "toast", text: text });
    host.appendChild(t);
    setTimeout(function () { t.classList.add("out"); setTimeout(function () { t.remove(); }, 300); }, 3800);
  };

  // Biểu mẫu đăng ký (danh sách chờ hoặc bản tin), dùng trong hộp thoại, trang Bảng giá, chân trang.
  DT.signupForm = function (kind, opts) {
    opts = opts || {};
    var st = A.status(kind), wrap = el("div", { class: "signup" });
    function done(res) {
      DT.fill(wrap, [el("p", { class: "ok-note", role: "status", text: res.text }),
        res.href ? el("p", {}, el("a", { class: "btn primary", href: res.href, text: "Mở thư đã điền sẵn" })) : null]);
      if (opts.onDone) opts.onDone(res);
    }
    if (st && !opts.again) {
      wrap.appendChild(el("p", { class: "ok-note", text: (kind === "waitlist" ? "Bạn đã ở trong danh sách chờ gói Pro" : "Bạn đã đăng ký bản tin") + " từ " + fmt.date((st.at || "").slice(0, 10)) + "." }));
      return wrap;
    }
    var idp = "f-" + kind + "-" + (opts.idSuffix || "x");
    var email = el("input", { type: "email", id: idp + "-email", autocomplete: "email", placeholder: "ten@gmail.com", inputmode: "email" });
    var err = el("p", { class: "field-err", role: "alert" });
    var interval = "month", controls = [];
    if (kind === "waitlist") {
      controls.push(el("fieldset", { class: "seg-ctl" }, [el("legend", { text: "Kỳ thanh toán dự kiến" })].concat([["month", "Theo tháng"], ["year", "Theo năm"]].map(function (o) {
        var r = el("input", { type: "radio", name: idp + "-int", value: o[0], checked: o[0] === (opts.interval || "month") });
        r.addEventListener("change", function () { if (r.checked) interval = o[0]; });
        return el("label", {}, [r, el("span", { text: o[1] })]);
      }))));
      interval = opts.interval || "month";
    }
    var needEmail = A.needEmail();
    var btn = el("button", { type: "submit", class: "btn primary", text: kind === "waitlist" ? "Vào danh sách chờ" : "Đăng ký bản tin" });
    var form = el("form", { class: "signup-form", novalidate: true }, controls.concat([
      el("label", { class: "field", for: idp + "-email" }, [needEmail ? "Email" : "Email (không bắt buộc)", email]),
      btn, err,
      el("p", { class: "small muted", text: A.mode === "claude" ? "Ghi vào tài khoản Claude của bạn; chỉ chủ trang đọc được. Rút tên bất cứ lúc nào ở trang Tài khoản." :
        "Chỉ dùng để báo tin của trang, không chia sẻ cho bên thứ ba. Rút tên bất cứ lúc nào." })]));
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      btn.disabled = true; err.textContent = "";
      A.submit(kind, { email: email.value.trim(), interval: interval }).then(function (res) {
        btn.disabled = false;
        if (res.ok) { done(res); DT.toast(res.via === "mail" ? "Đã mở thư điền sẵn" : "Đã ghi nhận"); return; }
        var e2 = res.errors || {};
        err.textContent = e2.email || e2.interval || e2.form || "Chưa gửi được.";
        if (e2.email) email.focus();
      });
    });
    wrap.appendChild(form);
    return wrap;
  };

  DT.waitlistDialog = function (interval, why) {
    var body = el("div", {}, [
      why ? el("p", { class: "lede", text: why }) : null,
      el("p", { class: "small muted", text: (A.commerce && A.commerce.launch_note) || "" }),
      DT.signupForm("waitlist", { interval: interval, idSuffix: "dlg" })]);
    return DT.modal("Gói Pro: danh sách chờ", body);
  };
  DT.proGate = function (feature) { DT.waitlistDialog("month", feature + " thuộc gói Pro, đang mở danh sách chờ."); };

  // ---- Đầu trang: tìm kiếm, chuông cảnh báo, tài khoản, nút Pro, menu di động --------------------
  function icon(name) {
    var P = {
      search: "<circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/>",
      bell: "<path d='M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z'/><path d='M10 20.5a2 2 0 0 0 4 0'/>",
      user: "<circle cx='12' cy='8.5' r='3.8'/><path d='M4.5 20c1.2-3.8 4-5.6 7.5-5.6s6.3 1.8 7.5 5.6'/>",
      menu: "<path d='M4 7h16M4 12h16M4 17h16'/>"
    };
    var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "ic");
    s.innerHTML = P[name];                                   // chuỗi tĩnh do trang tự viết
    return s;
  }
  DT.icon = icon;

  function buildHeader() {
    var host = document.getElementById("hdr-actions");
    if (!host) return;
    var badge = el("span", { class: "badge", hidden: true });
    var searchBtn = el("button", { type: "button", class: "search-btn", id: "open-search", "aria-label": "Tìm kiếm (Ctrl+K)" },
      [icon("search"), el("span", { class: "sb-text", text: "Tìm mã, công cụ, bài viết" }), el("kbd", { text: "Ctrl K" })]);
    var bell = el("button", { type: "button", class: "icon-btn", id: "bell", "aria-haspopup": "dialog", "aria-label": "Cảnh báo" }, [icon("bell"), badge]);
    var acct = el("a", { class: "icon-btn", id: "acct-btn", href: "#tai-khoan", "aria-label": "Tài khoản" }, icon("user"));
    var pro = el("a", { class: "btn primary pro-btn", href: "#bang-gia", text: "Gói Pro" });
    var menu = el("button", { type: "button", class: "icon-btn menu-btn", id: "menu-btn", "aria-expanded": "false", "aria-controls": "main-nav", "aria-label": "Mở menu" }, icon("menu"));
    host.replaceChildren(searchBtn, bell, acct, pro, menu);
    searchBtn.addEventListener("click", function () { if (DT.openSearch) DT.openSearch(); });
    bell.addEventListener("click", showAlerts);
    var nav = document.querySelector(".hdr .nav");
    if (nav) nav.id = "main-nav";
    menu.addEventListener("click", function () {
      var open = document.body.classList.toggle("nav-open");
      menu.setAttribute("aria-expanded", String(open));
      menu.setAttribute("aria-label", open ? "Đóng menu" : "Mở menu");
    });
    window.addEventListener("hashchange", function () { document.body.classList.remove("nav-open"); menu.setAttribute("aria-expanded", "false"); menu.setAttribute("aria-label", "Mở menu"); });
    function refresh() {
      var n = A.triggered().length;
      badge.hidden = !n; badge.textContent = n > 9 ? "9+" : String(n);
      bell.setAttribute("aria-label", n ? "Cảnh báo: " + n + " cảnh báo đang thoả" : "Cảnh báo: chưa có cảnh báo nào thoả");
      acct.setAttribute("aria-label", A.mode === "claude" ? "Tài khoản" + (A.user && A.user.name ? " của " + A.user.name : "") : "Tài khoản (chưa đăng nhập)");
      acct.classList.toggle("signed", A.mode === "claude");
    }
    A.onChange(refresh);
    refresh();
  }
  function showAlerts() {
    var hits = A.triggered(), body = el("div", { class: "stack" });
    if (!A.alerts.length) body.appendChild(el("p", { class: "muted", text: "Bạn chưa đặt cảnh báo nào. Vào trang Theo dõi để đặt ngưỡng cho chỉ số, vàng hoặc đô la." }));
    else if (!hits.length) body.appendChild(el("p", { class: "muted", text: "Chưa có cảnh báo nào thoả theo số liệu cuối ngày mới nhất (" + A.alerts.length + " cảnh báo đang bật)." }));
    else body.appendChild(el("ul", { class: "alert-list" }, hits.map(function (h) {
      return el("li", {}, [el("b", { text: A.describe(h.alert) }), el("span", { class: "muted small", text: " Hiện tại " + fmt.num(h.quote.value, h.quote.digits) + " " + h.quote.unit + (h.quote.date ? ", ngày " + fmt.date(h.quote.date) : "") })]);
    })));
    body.appendChild(el("p", { class: "small muted", text: "Cảnh báo được so với số liệu cuối ngày mỗi khi bạn mở trang; trang chưa gửi email hay thông báo đẩy." }));
    var m = DT.modal("Cảnh báo", body);
    body.appendChild(el("p", {}, el("a", { class: "btn", href: "#theo-doi", text: "Quản lý theo dõi và cảnh báo", onclick: function () { m.close(); } })));
  }
  document.addEventListener("DOMContentLoaded", buildHeader);
})();
