// Giao diện theo mùa và thời tiết: chọn mùa đúng theo miền và Tết, chọn đúng dự báo của ngày, mọi bộ màu đạt tương phản AA.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function load() {
  const noop = () => {};
  const win = { DTFinance: {}, matchMedia: () => ({ addEventListener: noop, matches: false }) };
  const doc = { documentElement: {}, createElement: () => ({ style: { setProperty: noop }, setAttribute: noop, appendChild: noop, addEventListener: noop }) };
  const js = (n) => fs.readFileSync(path.join(__dirname, "../../site/assets/js", n), "utf8");
  new Function("window", "document", "MutationObserver", "Intl", "getComputedStyle", "localStorage", js("core.js") + "\n" + js("ambient.js"))(
    win, doc, class { observe() {} }, Intl, () => ({ getPropertyValue: () => "" }), {});
  return win.DT;
}
const A = load().ambient;

const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const lum = (h) => { const c = hex(h); return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]); };
const contrast = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
// Phải khớp các biến trong app.css (nền, chữ phụ, màu tăng/giảm) của bộ nhận diện trieucao.com.
const BASE = { light: { surface: "#ffffff", plane: "#f6f8f7", ink2: "#4d5d57", up: "#127a12", down: "#c4302b" },
  dark: { surface: "#14201c", plane: "#0b1411", ink2: "#a0b1ab", up: "#53c556", down: "#f0716f" } };

test("mùa theo miền: Bắc bốn mùa, Nam mùa khô và mùa mưa", () => {
  assert.equal(A.season("2026-12-12", "bac"), "dong");
  assert.equal(A.season("2026-12-12", "nam"), "kho");
  assert.equal(A.season("2026-04-30", "bac"), "xuan");
  assert.equal(A.season("2026-05-01", "bac"), "ha");
  assert.equal(A.season("2026-05-01", "nam"), "mua_mua");
  assert.equal(A.season("2026-08-01", "bac"), "thu");
  assert.equal(A.season("2026-11-30", "nam"), "mua_mua");
});

test("Tết từ 14 ngày trước mùng 1 tới Rằm tháng Giêng, ưu tiên hơn mùa", () => {
  assert.equal(A.season("2026-02-17", "nam"), "tet");
  assert.equal(A.season("2026-02-03", "bac"), "tet");
  assert.equal(A.season("2026-02-02", "bac"), "xuan");
  assert.equal(A.season("2026-03-04", "bac"), "tet");
  assert.equal(A.season("2026-03-05", "bac"), "xuan");
  assert.equal(A.season("2027-01-23", "bac"), "tet");
  assert.equal(A.season("2027-01-22", "bac"), "dong");
  assert.equal(A.season("2031-01-25", "bac"), "dong");           // năm chưa có bảng Tết: mùa theo tháng
  assert.equal(A.season("2031-02-01", "bac"), "xuan");
});

test("ngày tính theo giờ Việt Nam", () => {
  assert.equal(A.isoVN(Date.UTC(2026, 11, 12, 16, 59)), "2026-12-12");
  assert.equal(A.isoVN(Date.UTC(2026, 11, 12, 17, 0)), "2026-12-13");
});

test("chỉ dùng dự báo của đúng ngày, thiếu thì không đoán", () => {
  const climate = { cities: { hcm: { days: [{ date: "2026-12-13", kind: "may", tmax: 34, tmin: 26 }, { date: "2026-12-14", kind: "lạ" }] } } };
  assert.equal(A.weatherOn(climate, "hcm", "2026-12-13").kind, "may");
  assert.equal(A.weatherOn(climate, "hcm", "2026-12-15"), null);
  assert.equal(A.weatherOn(climate, "hcm", "2026-12-14"), null);
  assert.equal(A.weatherOn(climate, "hn", "2026-12-13"), null);
  assert.equal(A.weatherOn(null, "hcm", "2026-12-13"), null);
  const st = A.resolve({ city: "xyz" }, climate, Date.UTC(2026, 11, 13, 3));
  assert.deepEqual([st.city, st.season, st.weather], ["hcm", "kho", "may"]);
});

test("mọi tổ hợp mùa × thời tiết × nền đạt tương phản AA và không lẫn với màu tăng/giảm", () => {
  let n = 0;
  for (const season of Object.keys(A.PALETTES)) for (const sch of ["light", "dark"]) for (const weather of [null, ...Object.keys(A.WEATHER)]) {
    const t = A.tokens({ season, weather }, sch), b = BASE[sch], plane = t["--plane"] || b.plane, tag = `${season}/${sch}/${weather}`;
    for (const bg of [b.surface, plane, t["--accent-wash"]]) assert.ok(contrast(t["--accent"], bg) >= 4.5, `${tag} nhấn trên ${bg}`);
    assert.ok(contrast(t["--accent-ink"], t["--accent"]) >= 4.5, `${tag} chữ trên nút`);
    assert.ok(contrast(b.ink2, plane) >= 4.5, `${tag} chữ phụ trên nền`);
    for (const sem of [b.up, b.down]) {
      const d = hex(sem).reduce((s, v, i) => s + Math.abs(v - hex(t["--accent"])[i]), 0);
      assert.ok(d > 90, `${tag} màu nhấn quá gần màu tăng/giảm ${sem}`);
    }
    n++;
  }
  assert.equal(n, 7 * 2 * 5);
});
