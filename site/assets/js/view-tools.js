// Trang Công cụ: lãi kép, mua định kỳ trên số liệu quá khứ, phí và thuế một vòng giao dịch, mục tiêu tích luỹ.
(function () {
  "use strict";
  var DT = window.DT, el = DT.el, fmt = DT.fmt, F = DT.F;

  function numInput(id, value, step, oninput) {
    var inp = el("input", { id: id, type: "number", step: step || "any", value: String(value), inputmode: "decimal", oninput: function () { oninput(inp.value === "" ? 0 : +inp.value); } });
    return inp;
  }
  function tool(title, lede, controls, out) {
    return el("section", { class: "sec" }, [el("h2", { text: title }), el("p", { class: "lede", style: { "margin-bottom": "14px" }, text: lede }),
      el("div", { class: "controls" }, controls), out]);
  }

  function compound() {
    var s = { principal: 100, monthly: 5, rate: 8, years: 15 }, out = el("div", { class: "stack" });
    function draw() {
      var r = F.futureValue({ principal: s.principal * 1e6, monthly: s.monthly * 1e6, annualRate: s.rate / 100, years: s.years });
      DT.fill(out, [
        el("div", { class: "tiles", id: "fv-tiles" }, [DT.tile("Sau " + s.years + " năm", fmt.money(r.value)), DT.tile("Tổng tiền đã góp", fmt.money(r.invested)),
          DT.tile("Phần lãi sinh ra", fmt.money(r.interest), el("span", { class: "muted", text: r.value > 0 ? fmt.pct(r.interest / r.value, 0, false) + " giá trị cuối" : "" }))]),
        r.byYear.length ? DT.barFigure({ title: "Tiền góp và tiền lãi qua từng năm", sub: "Lãi suất " + fmt.num(s.rate, 1) + "%/năm, ghép lãi hằng tháng",
          cats: r.byYear.map(function (y) { return "Năm " + y.year; }), stack: true, height: 300, yFmt: fmt.money,
          groups: [{ name: "Tiền đã góp", color: 1, values: r.byYear.map(function (y) { return y.invested; }) }, { name: "Tiền lãi", color: 2, values: r.byYear.map(function (y) { return y.interest; }) }],
          table: function () { return { head: ["Năm", "Đã góp", "Tiền lãi", "Tổng"], rows: r.byYear.map(function (y) { return [String(y.year), fmt.money(y.invested), fmt.money(y.interest), fmt.money(y.value)]; }) }; } }) : null]);
    }
    var sec = tool("Lãi kép", "Một khoản ban đầu cộng tiền góp đều hằng tháng sẽ thành bao nhiêu với mức sinh lời giả định. Mức sinh lời là con số bạn tự nhập, không phải dự báo.", [
      DT.field("Vốn ban đầu (triệu)", numInput("fv-principal", s.principal, "10", function (v) { s.principal = v; draw(); })),
      DT.field("Góp mỗi tháng (triệu)", numInput("fv-monthly", s.monthly, "1", function (v) { s.monthly = v; draw(); })),
      DT.field("Sinh lời mỗi năm (%)", numInput("fv-rate", s.rate, "0.5", function (v) { s.rate = v; draw(); })),
      DT.field("Số năm", numInput("fv-years", s.years, "1", function (v) { s.years = Math.min(60, Math.max(0, v)); draw(); }))], out);
    draw();
    return sec;
  }

  function dcaTool(ch) {
    var out = el("div", { class: "stack" });
    if (!ch.channels.length) return tool("Mua định kỳ trên số liệu quá khứ", "", [], DT.emptyState("Chưa có dữ liệu kênh để chạy thử."));
    var s = { key: ch.channels[0].key, amount: 3, year: Math.max(ch.years[0], ch.years[ch.years.length - 1] - 5) };
    function draw() {
      var c = ch.channels.filter(function (x) { return x.key === s.key; })[0], lv = ch.levels[s.key], t = [], v = [];
      var lastDay = ch.last_day ? Date.parse(ch.last_day) / DT.DAY : Infinity;                // tháng cuối chưa trọn: dùng ngày số liệu thật
      ch.months.forEach(function (ym, i) { if (lv[i] != null) { t.push(Math.min(Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7), 0) / DT.DAY, lastDay)); v.push(lv[i]); } });
      var r = F.dca(t, v, s.amount * 1e6, { from: Date.UTC(s.year, 0, 1) / DT.DAY - 1 });
      if (!r) { out.replaceChildren(DT.emptyState(c.name + " chưa có số liệu từ năm " + s.year + ".")); return; }
      out.replaceChildren(
        el("div", { class: "tiles", id: "dca-tiles" }, [DT.tile("Đã góp qua " + r.n + " tháng", fmt.money(r.invested)), DT.tile("Giá trị hiện tại", fmt.money(r.value), DT.delta(r.totalReturn, 1)),
          DT.tile("Tỷ suất hoàn vốn mỗi năm (XIRR)", fmt.pct(r.xirr)), DT.tile("Nếu bỏ cả số tiền ngay từ đầu", fmt.money(r.lumpValue), DT.delta(r.lumpReturn, 1))]),
        DT.lineFigure({ title: "Góp " + fmt.money(s.amount * 1e6) + " mỗi tháng vào " + c.name, sub: "Mua vào cuối mỗi tháng từ " + fmt.day(r.first) + "; chưa trừ phí và thuế",
          series: [{ name: "Giá trị danh mục", color: 1, t: r.path.map(function (p) { return p[0]; }), v: r.path.map(function (p) { return p[2]; }) },
            { name: "Tiền đã góp", color: "muted", t: r.path.map(function (p) { return p[0]; }), v: r.path.map(function (p) { return p[1]; }) }],
          yFmt: fmt.money, endLabels: true, height: 320,
          table: function () {
            var rows = r.path.filter(function (p, i) { return new Date(p[0] * DT.DAY).getUTCMonth() === 11 || i === r.path.length - 1; });
            return { head: ["Thời điểm", "Đã góp", "Giá trị"], rows: rows.map(function (p) { return [fmt.day(p[0]), fmt.money(p[1]), fmt.money(p[2])]; }) };
          } }));
    }
    var sec = tool("Mua định kỳ trên số liệu quá khứ", "Thử lại quá khứ: nếu tháng nào cũng mua một số tiền cố định vào một kênh thì đến nay ra sao, so với bỏ toàn bộ số tiền đó ngay từ đầu.", [
      DT.field("Kênh", DT.select("dca-key", ch.channels.map(function (c) { return [c.key, c.name]; }), s.key, function (v) { s.key = v; draw(); })),
      DT.field("Mỗi tháng (triệu)", numInput("dca-amount", s.amount, "1", function (v) { s.amount = v; draw(); })),
      DT.field("Từ năm", DT.select("dca-year", ch.years.map(function (y) { return [y, String(y)]; }), s.year, function (v) { s.year = +v; draw(); }))], out);
    draw();
    return sec;
  }

  function trade(ref) {
    var d = ref.calculator_defaults || {}, out = el("div");
    var s = { buy: 50000, sell: 55000, qty: 1000, fee: (d.stock_fee || 0.0015) * 100, tax: (d.stock_sell_tax || 0.001) * 100 };
    function draw() {
      var r = F.tradeResult({ buyPrice: s.buy, sellPrice: s.sell, qty: s.qty, feeRate: s.fee / 100, taxRate: s.tax / 100 });
      out.replaceChildren(el("div", { class: "tiles", id: "trade-tiles" }, [
        DT.tile("Lãi/lỗ sau phí và thuế", fmt.vnd(r.net), DT.delta(r.netPct, 2)), DT.tile("Phí môi giới hai chiều", fmt.vnd(r.fees)),
        DT.tile("Thuế bán", fmt.vnd(r.tax)), DT.tile("Giá bán hoà vốn", fmt.num(r.breakeven, 0) + " ₫", el("span", { class: "muted", text: "cao hơn giá mua " + fmt.pct(r.breakeven / s.buy - 1, 2, false) }))]));
    }
    var sec = tool("Phí và thuế của một vòng mua bán cổ phiếu", "Thuế bán tính trên toàn bộ giá trị bán, kể cả khi lỗ. Phí môi giới tuỳ công ty chứng khoán nên hãy nhập mức của bạn.", [
      DT.field("Giá mua (₫)", numInput("tr-buy", s.buy, "100", function (v) { s.buy = v; draw(); })),
      DT.field("Giá bán (₫)", numInput("tr-sell", s.sell, "100", function (v) { s.sell = v; draw(); })),
      DT.field("Số cổ phiếu", numInput("tr-qty", s.qty, "100", function (v) { s.qty = v; draw(); })),
      DT.field("Phí mỗi chiều (%)", numInput("tr-fee", s.fee, "0.01", function (v) { s.fee = v; draw(); })),
      DT.field("Thuế bán (%)", numInput("tr-tax", s.tax, "0.01", function (v) { s.tax = v; draw(); }))], out);
    draw();
    return sec;
  }

  function goal() {
    var s = { target: 2000, years: 15, rate: 8, principal: 100, infl: 3.5 }, out = el("div");
    function draw() {
      var need = F.monthlyNeeded({ target: s.target * 1e6, principal: s.principal * 1e6, annualRate: s.rate / 100, years: s.years });
      var real = F.realRate(s.rate / 100, s.infl / 100), needReal = F.monthlyNeeded({ target: s.target * 1e6, principal: s.principal * 1e6, annualRate: real, years: s.years });
      out.replaceChildren(el("div", { class: "tiles", id: "goal-tiles" }, [
        DT.tile("Cần góp mỗi tháng", fmt.money(need)),
        DT.tile("Sinh lời thực sau lạm phát", fmt.pct(real, 1) + "/năm"),
        DT.tile("Cần góp nếu muốn giữ sức mua hôm nay", fmt.money(needReal), el("span", { class: "muted", text: "mục tiêu tính theo giá trị đồng tiền hiện tại" }))]));
    }
    var sec = tool("Mục tiêu tích luỹ", "Muốn có một khoản sau N năm thì mỗi tháng cần để ra bao nhiêu. Lạm phát làm mục tiêu danh nghĩa nhỏ đi theo thời gian nên có thêm cột tính theo sức mua.", [
      DT.field("Mục tiêu (triệu)", numInput("go-target", s.target, "100", function (v) { s.target = v; draw(); })),
      DT.field("Sau số năm", numInput("go-years", s.years, "1", function (v) { s.years = Math.max(1, v); draw(); })),
      DT.field("Đang có (triệu)", numInput("go-principal", s.principal, "10", function (v) { s.principal = v; draw(); })),
      DT.field("Sinh lời mỗi năm (%)", numInput("go-rate", s.rate, "0.5", function (v) { s.rate = v; draw(); })),
      DT.field("Lạm phát mỗi năm (%)", numInput("go-infl", s.infl, "0.5", function (v) { s.infl = v; draw(); }))], out);
    draw();
    return sec;
  }

  DT.views.tools = function () {
    return DT.loadAll(["channels", "reference"]).then(function (r) {
      var root = el("section", { class: "view" });
      var hasHist = r[0].channels && r[0].channels.length;
      root.appendChild(el("header", {}, [el("h1", { text: "Công cụ tính" }),
        el("p", { class: "lede", text: (hasHist ? "Bốn" : "Ba") + " phép tính hay dùng khi lên kế hoạch tiền bạc. Mọi tính toán chạy ngay trên trình duyệt của bạn, không gửi số liệu đi đâu." })]));
      if (!DT.isHidden("groups")) root.appendChild(el("p", { class: "ch-links prose" }, [["so-sanh-kenh", "So sánh nhiều kênh"], ["bat-dong-san", "Vay mua nhà, cho thuê", "realty"], ["tiet-kiem", "Lãi tiết kiệm"], ["bao-hiem-huu-tri", "Phí bảo hiểm"], ["kinh-doanh", "Điểm hòa vốn"], ["ngoai-hoi", "Đòn bẩy"], ["crypto", "Chịu rủi ro crypto", "crypto"]].filter(function (x) { return !x[2] || !DT.isHidden(x[2]); }).map(function (x) { return el("a", { href: "#" + x[0], text: x[1] }); })));
      [compound(), hasHist ? dcaTool(r[0]) : null, trade(r[1]), goal()].forEach(function (s) { if (s) root.appendChild(s); });
      var aff = DT.affiliateBox("tools"); if (aff) root.appendChild(aff);
      return root;
    });
  };
})();
