// Phần thuần của tính năng thương mại: tìm kiếm không dấu, cảnh báo ngưỡng, giới hạn gói, kiểm tra biểu mẫu.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../../site/assets/js/commerce-core.js");

test("bỏ dấu tiếng Việt và chuẩn hoá chuỗi", () => {
  assert.equal(C.norm("Vàng miếng SJC"), "vang mieng sjc");
  assert.equal(C.norm("Đô la Mỹ (giá bán)"), "do la my gia ban");
  assert.equal(C.norm("  Lãi   KÉP  "), "lai kep");
  assert.equal(C.norm(null), "");
});

test("xếp hạng tìm kiếm: trùng hẳn, đầu chuỗi, đầu từ, từ khoá, đủ các từ", () => {
  const items = [
    { title: "Công cụ tính", keywords: "lai kep phi thue" },
    { title: "Vàng thế giới", keywords: "GOLD_WORLD" },
    { title: "Vàng miếng SJC", keywords: "GOLD_SJC" },
    { title: "Tổng quan thị trường", keywords: "vang do la" },
    { title: "VN-Index", keywords: "VNINDEX chi so" }
  ];
  assert.deepEqual(C.searchRank(items, "vang").map((x) => x.title), ["Vàng thế giới", "Vàng miếng SJC", "Tổng quan thị trường"]);
  assert.equal(C.searchRank(items, "lãi kép")[0].title, "Công cụ tính");
  assert.equal(C.searchRank(items, "sjc")[0].title, "Vàng miếng SJC");
  assert.equal(C.searchRank(items, "vn index")[0].title, "VN-Index");
  assert.deepEqual(C.searchRank(items, "   "), []);
  assert.deepEqual(C.searchRank(items, "khongcogi"), []);
  assert.equal(C.searchRank(items.concat(items, items), "vang", 4).length, 4);
  const boosted = C.searchRank([{ title: "Vàng A" }, { title: "Vàng B", boost: 10 }], "vang");
  assert.equal(boosted[0].title, "Vàng B");
});

test("cảnh báo: vượt lên, xuống dưới, tăng, giảm theo %; bỏ qua mục thiếu số liệu", () => {
  const q = { VNINDEX: { value: 1643.33, chg: -0.0032 }, USD: { value: 26260, chg: null }, X: { value: null } };
  const alerts = [
    { id: "a", key: "VNINDEX", op: "above", level: 1600 },
    { id: "b", key: "VNINDEX", op: "below", level: 1600 },
    { id: "c", key: "VNINDEX", op: "down", level: 0.3 },
    { id: "d", key: "VNINDEX", op: "up", level: 0.1 },
    { id: "e", key: "USD", op: "up", level: 0.1 },
    { id: "f", key: "USD", op: "above", level: 26260 },
    { id: "g", key: "X", op: "above", level: 1 },
    { id: "h", key: "NOPE", op: "above", level: 1 },
    { id: "i", key: "VNINDEX", op: "weird", level: 1 },
    { id: "j", key: "VNINDEX", op: "above", level: "abc" }
  ];
  assert.deepEqual(C.evalAlerts(alerts, q).map((h) => h.alert.id), ["a", "c", "f"]);
  assert.deepEqual(C.evalAlerts([], q), []);
  assert.deepEqual(C.evalAlerts(undefined, q), []);
});

test("giới hạn gói", () => {
  assert.deepEqual(C.quota([1, 2], { watch: 5 }, "watch"), { ok: true, used: 2, max: 5 });
  assert.equal(C.quota([1, 2, 3, 4, 5], { watch: 5 }, "watch").ok, false);
  assert.equal(C.quota([1], {}, "watch").ok, true);
});

test("kiểm tra biểu mẫu", () => {
  assert.equal(C.isEmail("ten@gmail.com"), true);
  assert.equal(C.isEmail("ten@gmail"), false);
  assert.equal(C.isEmail("a b@x.vn"), false);
  assert.deepEqual(C.validateForm("newsletter", { email: "" }, false), {});
  assert.ok(C.validateForm("newsletter", { email: "" }, true).email);
  assert.ok(C.validateForm("newsletter", { email: "sai" }, false).email);
  assert.ok(C.validateForm("waitlist", { email: "", interval: "week" }, false).interval);
  assert.deepEqual(C.validateForm("waitlist", { email: "", interval: "year" }, false), {});
  const e = C.validateForm("contact", { message: "ngắn" }, false);
  assert.ok(e.message && e.topic);
  assert.deepEqual(C.validateForm("contact", { message: "Báo lỗi: VN30 hiển thị sai ngày", topic: "Báo lỗi số liệu" }, false), {});
  assert.ok(C.validateForm("contact", { message: "x".repeat(3001), topic: "Khác" }, false).message);
});

test("mã định danh không trùng", () => {
  const s = new Set(Array.from({ length: 500 }, C.uid));
  assert.equal(s.size, 500);
});
