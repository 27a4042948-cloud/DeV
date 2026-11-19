import datetime as dt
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
    return f"{p[:2]}-{p[2:4]} {p[4:7]}.{p[7:]}" if len(p) == 9 else p
