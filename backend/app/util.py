import datetime as dt
import re
#Múi giờ
VN = dt.timezone(dt.timedelta(hours=7))
#Nhận thời gian thực hiện tại
def now() -> dt.datetime:
    return dt.datetime.now(VN).replace(microsecond=0)
#Chuyển đổi biển số
def norm(plate: str) -> str:
    """Chuẩn hoá biển số: '29-B1 123.45' -> '29B112345'."""
    return "".join(c for c in (plate or "").upper() if c.isalnum())
# Chuyển định dạng biển số viết cho chuẩn
def fmt_plate(p: str) -> str:
    if len(p) == 9: return f"{p[:4]}-{p[4:7]}.{p[7:]}"
    if len(p) == 8: return f"{p[:4]}-{p[4:]}"
    return p

# Biển xe máy/ô tô sau khi chuẩn hoá: 2 số tỉnh + 1-2 chữ + 4-6 số
PLATE_OK = re.compile(r"\d{2}[A-ZĐ]{1,2}\d{4,6}")
def valid_plate(p: str) -> bool:
    return 7 <= len(p) <= 10 and bool(PLATE_OK.fullmatch(p))
# Mã thẻ từ: đầu đọc thẻ thường gõ ra một chuỗi chữ/số
def norm_card(c: str) -> str:
    return "".join(ch for ch in (c or "").upper() if ch.isalnum())

# 124000 -> "124.000 đ" (dấu chấm ngăn cách hàng nghìn như giao diện)
def vnd(n) -> str:
    return f"{int(n):,}".replace(",", ".") + " đ"