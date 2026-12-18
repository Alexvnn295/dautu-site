"""Bản Python của DT.fmt (định dạng số kiểu Việt Nam) để đối chiếu chữ hiển thị trên giao diện."""


def vn_num(x: float, d: int = 0) -> str:
    s = f"{abs(x):,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return ("−" if x < 0 and float(f"{abs(x):.{d}f}") != 0 else "") + s


def vn_money(x: float) -> str:
    a = abs(x)
    sign = "−" if x < 0 else ""
    if a >= 1e9:
        return sign + vn_num(a / 1e9, 0 if a >= 1e11 else 2) + " tỷ"
    if a >= 1e6:
        return sign + vn_num(a / 1e6, 0 if a >= 1e8 else 1) + " triệu"
    return sign + vn_num(a) + " ₫"


def vn_pct(x: float, d: int = 1, signed: bool = True) -> str:
    body = vn_num(abs(x) * 100, d) + "%"
    if float(f"{abs(x) * 100:.{d}f}") == 0:
        return body
    if not signed:
        return ("−" if x < 0 else "") + body
    return ("+" if x > 0 else "−") + body
