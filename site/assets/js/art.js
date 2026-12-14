// Minh hoạ nét mảnh cho năm kênh đầu tư (tự vẽ, không dùng hình của bên thứ ba). Màu lấy từ biến CSS nên đổi theo mùa
// và theo nền sáng/tối; nến vẽ đặc/rỗng bằng màu nhấn, không dùng đỏ/xanh để hình minh hoạ không gợi ý chiều thị trường.
(function () {
  "use strict";
  var DT = window.DT;

  var HERO = [
    "<svg viewBox='0 0 460 250' role='img' aria-label='Minh hoạ năm kênh đầu tư: tiết kiệm, vàng, đô la, quỹ mở, cổ phiếu' class='art-hero'>",
    "<defs><linearGradient id='art-area' x1='0' y1='0' x2='0' y2='1'><stop offset='0' style='stop-color:var(--accent);stop-opacity:.20'/>",
    "<stop offset='1' style='stop-color:var(--accent);stop-opacity:0'/></linearGradient></defs>",
    // lưới nền
    "<g class='art-grid'><path d='M10 60H450M10 110H450M10 160H450'/><path class='base' d='M10 214H450'/></g>",
    // đường giá xuyên suốt
    "<path class='art-area' d='M12 200C52 196 70 172 104 176S160 150 196 156S262 120 300 126S366 82 398 88S440 54 452 50L452 214L12 214Z'/>",
    "<path class='art-curve' d='M12 200C52 196 70 172 104 176S160 150 196 156S262 120 300 126S366 82 398 88S440 54 452 50'/>",
    "<circle class='art-halo' cx='452' cy='50' r='9'/><circle class='art-dot' cx='452' cy='50' r='3.5'/>",
    // 1. tiết kiệm: toà ngân hàng
    "<g class='art-save'><polygon points='24,150 52,128 80,150'/><rect x='24' y='150' width='56' height='6' rx='1'/>",
    "<rect class='hollow' x='30' y='160' width='8' height='36'/><rect class='hollow' x='48' y='160' width='8' height='36'/><rect class='hollow' x='66' y='160' width='8' height='36'/>",
    "<rect x='20' y='198' width='64' height='8' rx='1'/></g>",
    // 2. vàng: ba thỏi
    "<g class='art-gold'><polygon points='110,206 116,190 136,190 142,206'/><polygon points='142,206 148,190 168,190 174,206'/>",
    "<polygon points='126,190 132,174 152,174 158,190'/><path class='shine' d='M136 179H148'/></g>",
    // 3. đô la: tờ tiền và đồng xu
    "<g class='art-usd'><rect x='200' y='166' width='58' height='30' rx='4' transform='rotate(-9 229 181)'/>",
    "<circle class='coin' cx='246' cy='190' r='18'/><circle class='ring' cx='246' cy='190' r='13'/>",
    "<text x='246' y='196' text-anchor='middle'>$</text></g>",
    // 4. quỹ mở: vòng phân bổ tài sản
    "<g class='art-fund' transform='rotate(-90 322 184)'><circle class='s1' cx='322' cy='184' r='21' stroke-dasharray='56 132'/>",
    "<circle class='s2' cx='322' cy='184' r='21' stroke-dasharray='40 132' stroke-dashoffset='-59'/>",
    "<circle class='s3' cx='322' cy='184' r='21' stroke-dasharray='27 132' stroke-dashoffset='-102'/></g>",
    // 5. cổ phiếu: bốn cây nến
    "<g class='art-stock'><path d='M392 178V210M406 170V202M420 176V204M434 156V194'/>",
    "<rect x='388' y='186' width='8' height='18' rx='1'/><rect class='hollow' x='402' y='176' width='8' height='20' rx='1'/>",
    "<rect class='hollow' x='416' y='184' width='8' height='12' rx='1'/><rect x='430' y='162' width='8' height='26' rx='1'/></g>",
    // nhãn
    "<g class='art-label'><text x='52' y='236'>Tiết kiệm</text><text x='142' y='236'>Vàng</text><text x='232' y='236'>Đô la</text>",
    "<text x='322' y='236'>Quỹ mở</text><text x='412' y='236'>Cổ phiếu</text></g>",
    "</svg>"
  ].join("");

  DT.art = {
    hero: function () {
      var box = DT.el("div", { class: "hero-art" });
      box.innerHTML = HERO;                       // chuỗi tĩnh do trang tự viết, không chứa dữ liệu người dùng
      return box;
    }
  };
})();
