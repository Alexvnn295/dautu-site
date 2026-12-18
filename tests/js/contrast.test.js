// Quy tắc chọn màu chữ trên nền màu (DT.inkOn): với MỌI màu nền, chữ được chọn phải đạt tương phản WCAG AA (≥ 4,5:1).
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// Nạp core.js trong một môi trường giả tối thiểu (không cần trình duyệt) để lấy DT.inkOn và DT.mix.
function loadCore() {
  const noop = () => {};
  const win = { DTFinance: {}, matchMedia: () => ({ addEventListener: noop }) };
  const doc = { documentElement: {}, createElement: () => ({ style: { setProperty: noop }, setAttribute: noop, appendChild: noop, addEventListener: noop }) };
  const src = fs.readFileSync(path.join(__dirname, "../../site/assets/js/core.js"), "utf8");
  new Function("window", "document", "MutationObserver", "Intl", "getComputedStyle", "localStorage", src)(
    win, doc, class { observe() {} }, Intl, () => ({ getPropertyValue: () => "" }), {});
  return win.DT;
}
const DT = loadCore();

const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
const lum = (rgb) => 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
function contrast(a, b) { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }

test("inkOn đạt AA trên toàn bộ không gian màu (lấy mẫu dày)", () => {
  let worst = 99;
  for (let r = 0; r <= 255; r += 5) for (let g = 0; g <= 255; g += 5) for (let b = 0; b <= 255; b += 5) {
    const bg = [r, g, b], c = contrast(hex(DT.inkOn(bg)), bg);
    if (c < worst) worst = c;
  }
  assert.ok(worst >= 4.5, `tương phản thấp nhất ${worst.toFixed(3)}`);
});

test("inkOn đạt AA trên mọi ô bảng nhiệt và thanh phân đoạn của cả hai giao diện", () => {
  const themes = {
    light: { pos: "#257de0", neg: "#dc3c3d", mid: "#efefef", s: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"] },
    dark: { pos: "#338ced", neg: "#eb6263", mid: "#383838", s: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"] },
  };
  for (const [name, tk] of Object.entries(themes)) {
    for (const pole of [tk.pos, tk.neg]) for (let k = 0; k <= 100; k++) {
      const bg = DT.mix(pole, tk.mid, (12 + k * 0.78) / 100);
      assert.ok(contrast(hex(DT.inkOn(bg)), bg) >= 4.5, `${name} ${pole} k=${k}`);
    }
    for (const s of tk.s) assert.ok(contrast(hex(DT.inkOn(s)), hex(s)) >= 4.5, `${name} ${s}`);
  }
});

test("mix trộn tuyến tính trong sRGB và đọc được nhiều kiểu ghi màu", () => {
  assert.deepEqual(DT.mix("#ffffff", "#000000", 0.5), [128, 128, 128]);
  assert.deepEqual(DT.mix("#fff", "rgb(0, 0, 0)", 1), [255, 255, 255]);
  assert.deepEqual(DT.mix("rgba(10, 20, 30, 0.5)", "#000", 1), [10, 20, 30]);
  assert.equal(DT.css([1, 2, 3]), "rgb(1, 2, 3)");
  assert.equal(DT.inkOn("#ffffff"), "#000000");
  assert.equal(DT.inkOn("#000000"), "#ffffff");
});

test("định dạng số kiểu Việt Nam", () => {
  const f = DT.fmt;
  assert.equal(f.num(1234567.891, 2), "1.234.567,89");
  assert.equal(f.pct(0.1234), "+12,3%");
  assert.equal(f.pct(-0.1234, 1), "−12,3%");
  assert.equal(f.pct(-0.0004, 0), "0%");                       // làm tròn về 0 thì không mang dấu
  assert.equal(f.pct(0.0004, 1), "0,0%");
  assert.equal(f.pct(-0.05, 1, false), "−5,0%");
  assert.equal(f.pct(null), "—");
  assert.equal(f.money(2010000000), "2,01 tỷ");
  assert.equal(f.money(150e9), "150 tỷ");
  assert.equal(f.money(216e6), "216 triệu");
  assert.equal(f.money(5.04e6), "5,0 triệu");
  assert.equal(f.money(-4787500), "−4,8 triệu");                // tiền gọn: từ 1 triệu trở lên thì rút gọn
  assert.equal(f.vnd(-4787500), "−4.787.500 ₫");               // tiền chính xác tới đồng
  assert.equal(f.money(999999), "999.999 ₫");
  assert.equal(f.money(NaN), "—");
  assert.equal(f.vnd(50201), "50.201 ₫");
  assert.equal(f.mult(1.493), "1,49 lần");
  assert.equal(f.date("2026-12-10"), "10/12/2026");
  assert.equal(f.day(20797), "10/12/2026");
  assert.equal(f.dayIso(0), "1970-01-01");
});

test("joinSeries ghép phần tuần và phần ngày", () => {
  assert.deepEqual(DT.joinSeries({ w: { t: [1, 8], v: [10, 11] }, d: { t: [9, 10], v: [12, 13] } }), { t: [1, 8, 9, 10], v: [10, 11, 12, 13] });
  assert.deepEqual(DT.joinSeries({ t: [1], v: [2] }), { t: [1], v: [2] });
  assert.deepEqual(DT.joinSeries(undefined), { t: [], v: [] });
});
