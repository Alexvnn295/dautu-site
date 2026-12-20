// Phần thuần (không đụng DOM) của các tính năng thương mại: tìm kiếm, cảnh báo ngưỡng, giới hạn gói, kiểm tra biểu mẫu.
// Chạy được cả trong trình duyệt lẫn Node để kiểm thử (tests/js/commerce.test.js).
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.DTCommerce = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Bỏ dấu tiếng Việt, chữ thường, gộp khoảng trắng: "Vàng miếng SJC" → "vang mieng sjc".
  function norm(s) {
    return String(s == null ? "" : s).normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d").replace(/Đ/g, "d").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  }

  // Xếp hạng mục tìm kiếm. items: [{title, keywords?, kind, href}]. Điểm: trùng hẳn > đầu chuỗi > đầu từ > chứa > khớp đủ các từ.
  function searchRank(items, query, limit) {
    var q = norm(query);
    if (!q) return [];
    var words = q.split(" ");
    var out = [];
    items.forEach(function (it, i) {
      var t = norm(it.title), k = norm(it.keywords || ""), hay = t + " " + k, score = 0;
      if (t === q) score = 100;
      else if (t.indexOf(q) === 0) score = 80;
      else if ((" " + t).indexOf(" " + q) >= 0) score = 60;
      else if (t.indexOf(q) >= 0) score = 45;
      else if ((" " + k).indexOf(" " + q) >= 0) score = 35;
      else if (words.every(function (w) { return (" " + hay).indexOf(" " + w) >= 0; })) score = 25;
      else if (words.every(function (w) { return hay.indexOf(w) >= 0; })) score = 10;
      if (score) out.push({ item: it, score: score + (it.boost || 0), i: i });
    });
    out.sort(function (a, b) { return b.score - a.score || a.i - b.i; });
    return out.slice(0, limit || 12).map(function (x) { return x.item; });
  }

  var OPS = {
    above: { label: "vượt lên trên", test: function (q, lv) { return q.value >= lv; } },
    below: { label: "xuống dưới", test: function (q, lv) { return q.value <= lv; } },
    up: { label: "tăng trong phiên từ (%)", test: function (q, lv) { return q.chg != null && q.chg * 100 >= lv; } },
    down: { label: "giảm trong phiên từ (%)", test: function (q, lv) { return q.chg != null && -q.chg * 100 >= lv; } }
  };

  // So cảnh báo với giá cuối ngày. alerts: [{id, key, op, level}]; quotes: {key: {name, value, chg, date}}.
  // Trả về [{alert, quote}] cho mỗi cảnh báo đang thoả; cảnh báo của mục chưa có số liệu thì bỏ qua (không đoán).
  function evalAlerts(alerts, quotes) {
    var hits = [];
    (alerts || []).forEach(function (a) {
      var q = quotes[a.key], op = OPS[a.op], lv = +a.level;
      if (!q || q.value == null || !isFinite(q.value) || !op || !isFinite(lv)) return;
      if (op.test(q, lv)) hits.push({ alert: a, quote: q });
    });
    return hits;
  }

  // Còn thêm được không theo giới hạn gói. limits: {watch, alerts}; trả {ok, used, max}.
  function quota(list, limits, key) {
    var max = limits && limits[key], used = (list || []).length;
    return { ok: !(max > 0) || used < max, used: used, max: max || null };
  }

  function isEmail(s) { return /^[^\s@]{1,64}@[^\s@]{1,190}\.[a-z]{2,24}$/i.test(String(s || "").trim()); }

  // Kiểm tra biểu mẫu trước khi gửi. kind: waitlist | newsletter | contact. needEmail: bắt buộc email (khi không có tài khoản).
  function validateForm(kind, data, needEmail) {
    var errs = {};
    var email = String(data.email || "").trim();
    if (email && !isEmail(email)) errs.email = "Địa chỉ email chưa đúng dạng, ví dụ ten@gmail.com.";
    else if (!email && needEmail) errs.email = "Cần email để báo cho bạn khi có tin.";
    if (kind === "contact") {
      var msg = String(data.message || "").trim();
      if (msg.length < 10) errs.message = "Nội dung cần ít nhất 10 ký tự.";
      else if (msg.length > 3000) errs.message = "Nội dung dài quá 3.000 ký tự.";
      if (!data.topic) errs.topic = "Chọn một chủ đề.";
    }
    if (kind === "waitlist" && ["month", "year"].indexOf(data.interval) < 0) errs.interval = "Chọn kỳ thanh toán dự kiến.";
    return errs;
  }

  // Mã định danh ngắn cho mục theo dõi/cảnh báo.
  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

  return { norm: norm, searchRank: searchRank, OPS: OPS, evalAlerts: evalAlerts, quota: quota, isEmail: isEmail,
    validateForm: validateForm, uid: uid };
});
