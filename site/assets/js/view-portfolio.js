// Trang Danh mục: bảng tài sản do người dùng tự nhập, chỉ lưu trên trình duyệt của họ.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, F = DT.F;
  var KEY = "dautu.portfolio.v1", CLASSES = ["Cổ phiếu", "Quỹ mở", "Vàng", "Tiền gửi", "Tiền mặt", "Bất động sản", "Bảo hiểm và hưu trí", "Kinh doanh", "Crypto", "Ngoại tệ", "Khác"];
  // Gợi ý nhập cho từng nhóm: chữ mờ ở ô tên; one = nhóm thường ghi một dòng cho cả khoản
  var HINT = { "Cổ phiếu": ["Mã, ví dụ FPT"], "Quỹ mở": ["Mã quỹ"], "Vàng": ["SJC (theo lượng)"], "Tiền gửi": ["Ngân hàng, kỳ hạn", 1], "Tiền mặt": ["Tài khoản", 1], "Bất động sản": ["Căn hộ, đất, nhà phố", 1],
    "Bảo hiểm và hưu trí": ["Hợp đồng, quỹ", 1], "Kinh doanh": ["Tên cơ sở", 1], "Crypto": ["Mã, ví dụ BTC"], "Ngoại tệ": ["USD"], "Khác": ["Mã hoặc tên"] };
  var SAMPLE = { holdings: [{ cls: "Cổ phiếu", name: "", qty: 0, cost: 0, price: 0 }], targets: {} };

  // Chuẩn hoá mọi thứ đọc từ bộ nhớ trình duyệt hoặc do người dùng dán vào: sai kiểu thì bỏ, không để vỡ trang.
  function clean(p) {
    var o = { holdings: [], targets: {} };
    var list = p && Array.isArray(p.holdings) ? p.holdings : [];
    list.slice(0, 200).forEach(function (h) {
      if (!h || typeof h !== "object") return;
      var num = function (x) { x = +x; return isFinite(x) && x > 0 ? x : 0; };
      o.holdings.push({ cls: CLASSES.indexOf(h.cls) >= 0 ? h.cls : "Khác", name: String(h.name == null ? "" : h.name).slice(0, 60),
        qty: num(h.qty), cost: num(h.cost), price: num(h.price), debt: num(h.debt) });
    });
    if (!o.holdings.length) o.holdings.push({ cls: "Cổ phiếu", name: "", qty: 0, cost: 0, price: 0 });
    var tg = p && p.targets && typeof p.targets === "object" ? p.targets : {};
    CLASSES.forEach(function (c) { var t = +tg[c]; if (isFinite(t) && t > 0) o.targets[c] = Math.min(100, t); });
    return o;
  }

  // Tổng hợp theo kênh (hàm thuần): items là bảng chấm điểm của trang so sánh; một nhóm có nhiều kênh thì lấy điểm rút thấp nhất, mức giảm xấu nhất.
  DT.portfolioHealth = function (byClass, total, items) {
    var quick = 0, loss = 0, unknown = [], top = { cls: "", weight: 0 };
    Object.keys(byClass).forEach(function (c) {
      var g = byClass[c], its = items.filter(function (x) { return x.cls === c; }), drops = its.map(function (x) { return x.drop; }).filter(function (x) { return x != null; });
      if (!(g.value > 0)) return;
      if (g.weight > top.weight) top = { cls: c, weight: g.weight };
      if (c === "Tiền mặt") { quick += g.weight; return; }
      if (its.length && its[0].scores[1] >= 4) quick += g.weight;
      if (drops.length) loss += g.value * Math.max.apply(null, drops) / 100; else unknown.push(c);
    });
    return { quick: quick, loss: loss, unknown: unknown, top: top };
  };

  DT.views.portfolio = function () {
    var opt = function (key, name) { return DT.isHidden(key) ? Promise.resolve(null) : DT.load(name).catch(function () { return null; }); };
    return Promise.all([DT.loadAll(["stocks", "funds"]).catch(function () { return [{ rows: [] }, { rows: [] }]; }), opt("crypto", "crypto"), opt("groups", "groups"), DT.load("market").catch(function () { return {}; })]).then(function (z) {
      var r = z[0], coins = z[1], cmp = z[2] && z[2].compare, board = (DT.market || z[3]).board || DT.market || z[3], spot = board.spot || {}, prices = {};
      // Giá tự điền ngoài cổ phiếu và quỹ: crypto quy ra đồng, USD và vàng SJC theo giá ngân hàng, tiệm vàng mua vào.
      function autoPrice(cls, name) {
        var k = name.trim().toUpperCase();
        if (cls === "Cổ phiếu" || cls === "Quỹ mở") return prices[k];
        if (cls === "Crypto" && coins && spot.usd) { var c = coins.rows.filter(function (x) { return x.symbol === k; })[0], now = c && DT.cryptoNow(k); return c ? Math.round((now ? now.price : c.price) * spot.usd.buy) : null; }
        if (cls === "Ngoại tệ" && k === "USD" && spot.usd) return spot.usd.buy;
        if (cls === "Vàng" && k === "SJC" && spot.gold) return spot.gold.buy;
        return null;
      }
      r[0].rows.forEach(function (s) { prices[s.symbol] = s.price; });
      r[1].rows.forEach(function (f) { prices[f.code] = f.nav; });
      var state = clean(DT.store.get(KEY, SAMPLE)), saved = true;
      var root = el("section", { class: "view" });
      root.appendChild(el("header", {}, [el("h1", { text: "Danh mục của tôi" }),
        el("p", { class: "lede", text: "Ghi mọi khoản đang nắm giữ, từ cổ phiếu, tiền gửi, nhà đất tới crypto và phần vốn kinh doanh, để xem tài sản ròng, tỷ trọng và mức chịu rủi ro. Dữ liệu chỉ nằm trong trình duyệt này: không tài khoản, không gửi lên máy chủ. Muốn giữ lâu dài hoặc chuyển máy, hãy sao chép bản lưu ở cuối trang." })]));
      var body = el("tbody"), summary = el("div", { class: "stack" }), status = el("span", { class: "small muted", "aria-live": "polite" });
      var ioStatus = el("span", { class: "small muted", id: "pf-io-status", "aria-live": "polite" });
      var io = el("textarea", { id: "pf-json", class: "inp", rows: "4", style: { width: "100%", "font-size": "13px" }, "aria-label": "Bản lưu danh mục dạng JSON" });

      function persist() { saved = DT.store.set(KEY, state); status.textContent = saved ? "Đã lưu trên trình duyệt này" : "Trình duyệt không cho lưu; hãy sao chép bản lưu bên dưới"; }
      function drawSummary() {
        var live = state.holdings.filter(function (h) { return h.qty > 0 && h.price > 0; });
        if (!live.length) { summary.replaceChildren(DT.emptyState("Nhập ít nhất một dòng có số lượng và giá hiện tại để xem tổng hợp.")); return; }
        var s = F.portfolioSummary(live), tw = 0;
        Object.keys(state.targets).forEach(function (k) { tw += state.targets[k]; });
        var targets = {}; Object.keys(state.targets).forEach(function (k) { targets[k] = state.targets[k] / 100; });
        var parts = CLASSES.filter(function (c) { return s.byClass[c]; }).map(function (c) { return { name: c, value: s.byClass[c].value }; });
        var reb = F.rebalance(s.byClass, targets, s.total);
        var debt = live.reduce(function (a, h) { return a + (h.debt || 0); }, 0);
        DT.fill(summary, [
          el("div", { class: "tiles", id: "pf-tiles" }, [DT.tile("Tổng giá trị", fmt.money(s.total)), DT.tile("Tổng vốn", fmt.money(s.cost)), DT.tile("Lãi/lỗ", fmt.money(s.pnl), DT.delta(s.pnlPct, 1)),
            debt ? DT.tile("Tài sản ròng", fmt.money(s.total - debt), el("span", { class: "muted", text: "sau khi trừ nợ " + fmt.money(debt) })) : null]),
          el("div", { class: "panel" }, [el("h3", { text: "Tỷ trọng theo nhóm tài sản", style: { "margin-bottom": "10px" } }), DT.segBar(parts)]),
          DT.plainTable({ head: ["Nhóm", "Giá trị", "Tỷ trọng", "Mục tiêu", "Lệch so với mục tiêu"], rows: reb.map(function (x) {
            return [x.cls, fmt.money(s.byClass[x.cls] ? s.byClass[x.cls].value : 0), fmt.pct(x.weight, 1, false), x.target ? fmt.pct(x.target, 0, false) : "—",
              x.target ? (x.diffValue >= 0 ? "thừa " : "thiếu ") + fmt.money(Math.abs(x.diffValue)) : "—"];
          }) }),
          health(s, debt),
          tw > 0 && Math.abs(tw - 100) > 0.5 ? el("p", { class: "note", text: "Tổng tỷ trọng mục tiêu đang là " + fmt.num(tw, 0) + "%, chưa bằng 100%." }) : null,
          el("p", { class: "note", text: "Cột lệch là phép trừ giữa tỷ trọng hiện tại và mục tiêu do bạn tự đặt, không phải gợi ý mua bán." })]);
      }
      // Đọc danh mục theo kênh: phần rút nhanh, mức mất khi nhịp giảm xấu của từng kênh cùng lặp lại, độ tập trung.
      function health(s, debt) {
        if (!cmp) return null;
        var r = DT.portfolioHealth(s.byClass, s.total, cmp.items);
        return el("section", { class: "sec", id: "pf-health" }, [el("h3", { text: "Sức chịu rủi ro của danh mục" }),
          el("div", { class: "tiles" }, [DT.tile("Lấy ra được nhanh", fmt.pct(r.quick, 0, false), el("span", { class: "muted", text: "tiền mặt và kênh dễ rút" })), DT.tile("Mất khi các kênh cùng giảm xấu", "−" + fmt.money(r.loss), el("span", { class: "muted", text: fmt.pct(-r.loss / s.total, 1) + " tổng giá trị" + (r.unknown.length ? ", chưa tính " + r.unknown.join(", ").toLowerCase() : "") })),
            DT.tile("Nhóm lớn nhất", r.top.cls, el("span", { class: "muted", text: fmt.pct(r.top.weight, 0, false) + " tổng giá trị" })), debt ? DT.tile("Nợ trên tổng tài sản", fmt.pct(debt / s.total, 0, false)) : null]),
          el("p", { class: "note" }, ["Mức giảm xấu lấy từ bảng tham chiếu của trang ", el("a", { href: "#so-sanh-kenh", text: "So sánh nhiều kênh" }), ". Đây là phép thử, không phải dự báo; lần sau có thể sâu hơn."])]);
      }
      function row(h, i) {
        function num(key, label) {
          var inp = el("input", { type: "number", class: "inp", step: "any", min: "0", value: h[key] || "", "aria-label": label + ", dòng " + (i + 1), "data-k": key, style: { width: "8.5em" },
            oninput: function () { h[key] = +inp.value || 0; persist(); drawSummary(); valCell.textContent = fmt.money(h.qty * h.price); } });
          return inp;
        }
        var price = num("price", "Giá hiện tại"), valCell = el("td", { class: "num", text: fmt.money(h.qty * h.price) });
        var name = el("input", { type: "text", class: "inp", value: h.name, placeholder: HINT[h.cls][0], "aria-label": "Mã hoặc tên, dòng " + (i + 1), "data-k": "name", style: { width: "9em" },
          oninput: function () {
            h.name = name.value; var p = autoPrice(h.cls, name.value);
            if (p) { h.price = p; price.value = p; valCell.textContent = fmt.money(h.qty * h.price); }
            persist(); drawSummary();
          } });
        var cls = DT.select("pf-cls-" + i, CLASSES.map(function (c) { return [c, c]; }), h.cls, function (v) { h.cls = v; name.placeholder = HINT[v][0]; if (HINT[v][1] && !h.qty) { h.qty = 1; body.children[i].querySelector('[data-k="qty"]').value = 1; } persist(); drawSummary(); });
        cls.setAttribute("aria-label", "Nhóm tài sản, dòng " + (i + 1));
        return el("tr", {}, [el("td", { class: "l" }, cls), el("td", { class: "l" }, name), el("td", {}, num("qty", "Số lượng")), el("td", {}, num("cost", "Giá vốn mỗi đơn vị")), el("td", {}, price), valCell, el("td", {}, num("debt", "Còn nợ")),
          el("td", {}, el("button", { type: "button", class: "btn quiet", text: "Xoá", "aria-label": "Xoá dòng " + (i + 1), onclick: function () { state.holdings.splice(i, 1); persist(); drawRows(); drawSummary(); } }))]);
      }
      function drawRows() { body.replaceChildren.apply(body, state.holdings.map(row)); }
      function drawTargets() {
        return el("div", { class: "controls" }, CLASSES.map(function (c) {
          var inp = el("input", { type: "number", min: "0", max: "100", step: "5", value: state.targets[c] || "", placeholder: "0", id: "pf-t-" + CLASSES.indexOf(c),
            oninput: function () { var v = +inp.value || 0; if (v > 0) state.targets[c] = Math.min(100, v); else delete state.targets[c]; persist(); drawSummary(); } });
          return DT.field(c + " (%)", inp);
        }));
      }
      var targetBox = el("div", {}, drawTargets());
      // Xoá hết cần bấm hai lần (không dùng hộp thoại xác nhận của trình duyệt).
      var armed = null, wipe = el("button", { type: "button", class: "btn quiet", id: "pf-wipe", text: "Xoá toàn bộ danh mục", onclick: function () {
        if (!armed) {
          wipe.textContent = "Bấm lần nữa để xoá hết";
          armed = setTimeout(function () { armed = null; wipe.textContent = "Xoá toàn bộ danh mục"; }, 4000);
          return;
        }
        clearTimeout(armed); armed = null; wipe.textContent = "Xoá toàn bộ danh mục";
        state = clean(SAMPLE); persist(); drawRows(); targetBox.replaceChildren(drawTargets()); drawSummary(); ioStatus.textContent = "Đã xoá danh mục";
      } });
      root.appendChild(el("div", { class: "boxed", tabindex: "0", role: "group", "aria-label": "Bảng danh mục, cuộn được bằng bàn phím" }, el("table", { class: "tbl" }, [
        el("thead", {}, el("tr", {}, ["Nhóm", "Mã/tên", "Số lượng", "Giá vốn/đơn vị (₫)", "Giá hiện tại (₫)", "Giá trị", "Còn nợ (₫)", "Thao tác"].map(function (h, i) {
          return el("th", { class: i < 2 ? "l" : "", scope: "col" }, i === 7 ? el("span", { class: "sr-only", text: h }) : h); }))), body])));
      root.appendChild(el("div", { class: "row", style: { "margin-top": "10px" } }, [
        el("button", { type: "button", class: "btn primary", id: "pf-add", text: "Thêm dòng", onclick: function () { state.holdings.push({ cls: "Cổ phiếu", name: "", qty: 0, cost: 0, price: 0 }); persist(); drawRows(); } }), status]));
      root.appendChild(el("div", { class: "cr-pick", id: "pf-quick", role: "group", "aria-label": "Thêm nhanh theo kênh", style: { "margin-top": "12px" } }, CLASSES.map(function (c) {
        return el("button", { type: "button", text: "+ " + c, onclick: function () {
          var blank = state.holdings.length === 1 && !state.holdings[0].name && !state.holdings[0].qty && !state.holdings[0].price;
          if (blank) state.holdings.pop();
          state.holdings.push({ cls: c, name: "", qty: HINT[c][1] || 0, cost: 0, price: 0, debt: 0 }); persist(); drawRows(); drawSummary();
          body.lastChild.querySelector('[data-k="name"]').focus();
        } });
      })));
      root.appendChild(el("p", { class: "note", style: { "margin-top": "8px" }, text: "Gõ mã cổ phiếu, mã quỹ, mã crypto, USD hoặc SJC có trong dữ liệu của trang thì giá hiện tại tự điền theo giá bạn bán được. Nhà đất, tiền gửi, bảo hiểm, kinh doanh: để số lượng là 1 rồi ghi tổng vốn đã bỏ và giá trị hiện tại; khoản vay ghi ở cột Còn nợ." }));
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Tỷ trọng mục tiêu (tuỳ chọn)" }), targetBox]));
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Tổng hợp" }), summary]));
      root.appendChild(el("section", { class: "sec" }, [el("h2", { text: "Bản lưu" }),
        el("p", { class: "lede", style: { "margin-bottom": "10px" }, text: "Sao chép đoạn dưới đây cất vào ghi chú của bạn; dán lại rồi bấm Nạp để khôi phục." }), io,
        el("div", { class: "row", style: { "margin-top": "10px" } }, [
          el("button", { type: "button", class: "btn", id: "pf-dump", text: "Tạo bản lưu", onclick: function () { io.value = JSON.stringify(state); io.select(); ioStatus.textContent = "Đã tạo bản lưu trong ô trên"; } }),
          el("button", { type: "button", class: "btn", text: "Sao chép", onclick: function () {
            io.value = JSON.stringify(state);
            (navigator.clipboard ? navigator.clipboard.writeText(io.value) : Promise.reject()).then(function () { ioStatus.textContent = "Đã sao chép bản lưu"; }, function () { io.select(); ioStatus.textContent = "Hãy bấm Ctrl+C để sao chép"; });
          } }),
          el("button", { type: "button", class: "btn", id: "pf-load", text: "Nạp", onclick: function () {
            try {
              var parsed = JSON.parse(io.value);
              if (!parsed || !Array.isArray(parsed.holdings)) throw new Error("thiếu danh sách");
              state = clean(parsed); persist(); drawRows(); targetBox.replaceChildren(drawTargets()); drawSummary(); ioStatus.textContent = "Đã nạp " + state.holdings.length + " dòng";
            } catch (e) { ioStatus.textContent = "Bản lưu không đọc được: hãy dán nguyên đoạn đã sao chép"; }
          } }),
          wipe, ioStatus])]));
      drawRows(); drawSummary();
      return root;
    });
  };
})();
