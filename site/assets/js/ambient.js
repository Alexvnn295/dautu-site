// Giao diện theo mùa và thời tiết. Chỉ đổi sắc nền nhạt, nền trang và một dải mảnh dưới đầu trang; KHÔNG đụng tới màu
// tăng/giảm, màu chuỗi biểu đồ hay màu bảng điện, để ý nghĩa số liệu luôn giữ nguyên. Thời tiết lấy từ meta.json
// (máy chủ dựng trang đã tải sẵn): trình duyệt không gọi dịch vụ thời tiết và không hỏi vị trí người xem.
(function () {
  "use strict";
  var DT = window.DT;
  var DAY = 86400000;

  // Mùng 1 Tết (dương lịch). Năm chưa có trong bảng thì bỏ qua giai đoạn Tết, dùng mùa theo tháng.
  var TET = { 2026: "2026-02-17", 2027: "2027-02-06", 2028: "2028-01-26", 2029: "2029-02-13", 2030: "2030-02-03" };
  var TET_BEFORE = 14, TET_AFTER = 15;          // từ 14 ngày trước mùng 1 tới Rằm tháng Giêng

  // [màu nhấn, nền nhạt của màu nhấn] cho nền sáng và nền tối. Màu nhấn luôn là xanh rêu của hệ sinh thái trieucao.com
  // để thương hiệu không đổi theo mùa; mùa chỉ đổi sắc nền nhạt. Mọi tổ hợp đạt tương phản ≥ 4,5:1 (xem ambient.test.js).
  var BRAND = { light: "#003527", dark: "#8fdcb9" };
  var PALETTES = {
    tet: { name: "Tết", light: [BRAND.light, "#f6ebe3"], dark: [BRAND.dark, "#2a211b"] },
    xuan: { name: "Mùa xuân", light: [BRAND.light, "#e8f2ea"], dark: [BRAND.dark, "#16301f"] },
    ha: { name: "Mùa hạ", light: [BRAND.light, "#e2f0ee"], dark: [BRAND.dark, "#132f2c"] },
    thu: { name: "Mùa thu", light: [BRAND.light, "#f2ede1"], dark: [BRAND.dark, "#2a2619"] },
    dong: { name: "Mùa đông", light: [BRAND.light, "#e4efe9"], dark: [BRAND.dark, "#173129"] },
    kho: { name: "Mùa khô", light: [BRAND.light, "#f0eee2"], dark: [BRAND.dark, "#28271a"] },
    mua_mua: { name: "Mùa mưa", light: [BRAND.light, "#e1eeec"], dark: [BRAND.dark, "#12302c"] }
  };
  var PLANES = {
    light: { nang: "#f7f7f2", may: "#f4f6f5", mua: "#eff4f3", giong: "#ebf1ef" },
    dark: { nang: "#11140f", may: "#0b1411", mua: "#0a1314", giong: "#091110" }
  };
  var ACCENT_INK = { light: "#ffffff", dark: "#062018" };
  var WEATHER = { nang: "Nắng", may: "Nhiều mây", mua: "Mưa", giong: "Dông" };
  var WEATHER_SHORT = { nang: "Nắng", may: "Mây", mua: "Mưa", giong: "Dông" };
  var CITIES = { hcm: { name: "TP.HCM", region: "nam" }, hn: { name: "Hà Nội", region: "bac" } };
  var TOKENS = ["--accent", "--accent-ink", "--accent-wash", "--plane"];

  function isoVN(ms) { return new Date(ms + 7 * 3600000).toISOString().slice(0, 10); }
  function dayNum(iso) { return Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / DAY; }

  // Mùa theo khí hậu từng miền: miền Bắc bốn mùa, miền Nam mùa khô (12–4) và mùa mưa (5–11); Tết ưu tiên hơn cả.
  function season(iso, region) {
    var tet = TET[+iso.slice(0, 4)];
    if (tet) {
      var diff = dayNum(iso) - dayNum(tet);
      if (diff >= -TET_BEFORE && diff <= TET_AFTER) return "tet";
    }
    var m = +iso.slice(5, 7);
    if (region === "nam") return m >= 5 && m <= 11 ? "mua_mua" : "kho";
    if (m >= 2 && m <= 4) return "xuan";
    if (m >= 5 && m <= 7) return "ha";
    if (m >= 8 && m <= 10) return "thu";
    return "dong";
  }

  // Dự báo của đúng ngày đang xem; dự báo cũ hoặc thiếu thì không đoán (trả null → chỉ đổi theo mùa).
  function weatherOn(climate, city, iso) {
    var c = climate && climate.cities && climate.cities[city];
    if (!c || !c.days) return null;
    for (var i = 0; i < c.days.length; i++) if (c.days[i].date === iso && WEATHER[c.days[i].kind]) return c.days[i];
    return null;
  }

  function scheme(root) {
    var t = root.getAttribute("data-theme");
    if (t === "light" || t === "dark") return t;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function resolve(prefs, climate, nowMs) {
    var iso = isoVN(nowMs), city = CITIES[prefs.city] ? prefs.city : "hcm";
    var s = season(iso, CITIES[city].region), w = weatherOn(climate, city, iso);
    return { iso: iso, city: city, season: s, day: w, weather: w ? w.kind : null };
  }

  // Bộ màu cần đặt cho một trạng thái; tách riêng để kiểm thử tương phản không cần trình duyệt.
  function tokens(state, sch) {
    var p = PALETTES[state.season][sch], out = { "--accent": p[0], "--accent-ink": ACCENT_INK[sch], "--accent-wash": p[1] };
    if (state.weather) out["--plane"] = PLANES[sch][state.weather];
    return out;
  }

  DT.ambient = { TET: TET, PALETTES: PALETTES, PLANES: PLANES, ACCENT_INK: ACCENT_INK, WEATHER: WEATHER, CITIES: CITIES,
    isoVN: isoVN, season: season, weatherOn: weatherOn, resolve: resolve, tokens: tokens };

  if (typeof document === "undefined" || !document.documentElement || !document.querySelector) return;

  var root = document.documentElement;
  var prefs = { mode: DT.store.get("ui.ambient", "auto"), theme: DT.store.get("ui.theme", "system"), city: DT.store.get("ui.city", "hcm") };
  var climate = null, state = null, chip = null;

  function applyTheme() {
    if (prefs.theme === "light" || prefs.theme === "dark") root.setAttribute("data-theme", prefs.theme);
    else root.removeAttribute("data-theme");
  }

  function paint() {
    state = resolve(prefs, climate, Date.now());
    TOKENS.forEach(function (k) { root.style.removeProperty(k); });
    if (prefs.mode === "classic") {
      root.removeAttribute("data-season"); root.removeAttribute("data-weather");
    } else {
      root.setAttribute("data-season", state.season);
      if (state.weather) root.setAttribute("data-weather", state.weather); else root.removeAttribute("data-weather");
      var t = tokens(state, scheme(root));
      Object.keys(t).forEach(function (k) { root.style.setProperty(k, t[k]); });
    }
    if (chip) chip.update();
  }

  function radios(name, legend, options, current, onPick) {
    var fs = DT.el("fieldset", {}, DT.el("legend", { text: legend }));
    options.forEach(function (o) {
      var input = DT.el("input", { type: "radio", name: name, value: o[0] });
      if (o[0] === current) input.checked = true;
      input.addEventListener("change", function () { if (input.checked) onPick(o[0]); });
      fs.appendChild(DT.el("label", { class: "check" }, [input, o[1]]));
    });
    return fs;
  }

  function buildChip() {
    var hdr = document.querySelector(".hdr .hdr-top") || document.querySelector(".hdr .wrap");
    if (!hdr) return null;
    var label = DT.el("span", { class: "amb-text" });
    var dot = DT.el("span", { class: "amb-dot", "aria-hidden": "true" });
    var btn = DT.el("button", { type: "button", class: "amb-chip", "aria-expanded": "false", "aria-controls": "amb-panel" }, [dot, label]);
    var note = DT.el("p", { class: "note" });
    var panel = DT.el("div", { id: "amb-panel", class: "amb-panel", role: "dialog", "aria-label": "Tuỳ chọn giao diện", hidden: true }, [
      radios("amb-mode", "Màu giao diện", [["auto", "Theo mùa và thời tiết"], ["classic", "Cổ điển, cố định"]], prefs.mode,
        function (v) { prefs.mode = v; DT.store.set("ui.ambient", v); paint(); }),
      radios("amb-theme", "Nền", [["system", "Theo máy"], ["light", "Sáng"], ["dark", "Tối"]], prefs.theme,
        function (v) { prefs.theme = v; DT.store.set("ui.theme", v); applyTheme(); }),
      radios("amb-city", "Thời tiết tại", [["hcm", "TP.HCM"], ["hn", "Hà Nội"]], prefs.city,
        function (v) { prefs.city = v; DT.store.set("ui.city", v); paint(); }),
      note
    ]);
    var box = DT.el("div", { class: "amb" }, [btn, panel]);
    function close() { panel.hidden = true; btn.setAttribute("aria-expanded", "false"); }
    btn.addEventListener("click", function () {
      var open = panel.hidden; panel.hidden = !open; btn.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) { close(); btn.focus(); } });
    document.addEventListener("click", function (e) { if (!panel.hidden && !box.contains(e.target)) close(); });
    var anchor = document.getElementById("hdr-actions");
    if (anchor && anchor.parentNode === hdr) hdr.insertBefore(box, anchor); else hdr.appendChild(box);
    return {
      update: function () {
        var s = PALETTES[state.season].name, city = CITIES[state.city].name, d = state.day;
        var w = d ? WEATHER_SHORT[d.kind] + " " + Math.round(d.tmax) + "°" : null;
        label.textContent = prefs.mode === "classic" ? "Giao diện" : s + (w ? " · " + w : "");
        btn.title = prefs.mode === "classic" ? "Tuỳ chọn giao diện" : s + (d ? ", " + WEATHER[d.kind].toLowerCase() + " " + Math.round(d.tmax) + "°C" : "") + " tại " + city;
        btn.setAttribute("aria-label", "Tuỳ chọn giao diện. Hiện tại: " + btn.title);
        note.textContent = d ? "Dự báo ngày " + DT.fmt.date(state.iso) + " tại " + city + ": " + WEATHER[d.kind].toLowerCase() + ", "
          + Math.round(d.tmin) + "–" + Math.round(d.tmax) + "°C. Nguồn: " + (climate.source || "dự báo thời tiết") + ". Màu tăng, giảm và màu biểu đồ không đổi theo giao diện."
          : "Chưa có dự báo thời tiết cho hôm nay nên giao diện chỉ đổi theo mùa. Màu tăng, giảm và màu biểu đồ không đổi theo giao diện.";
      }
    };
  }

  applyTheme();
  paint();                                      // mùa có ngay, không cần chờ dữ liệu
  if (window.matchMedia) window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
  new MutationObserver(function () { if (prefs.mode !== "classic") paint(); }).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
  document.addEventListener("DOMContentLoaded", function () { chip = buildChip(); if (chip) chip.update(); });
  DT.ambient.setClimate = function (c) { climate = c || null; paint(); };
  setInterval(function () { if (state && isoVN(Date.now()) !== state.iso) paint(); }, 600000);   // qua nửa đêm thì đổi ngày
})();
