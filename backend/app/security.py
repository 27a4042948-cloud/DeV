import base64, hashlib, hmac, json, os, time

SECRET = os.environ.get("SMARTPARK_SECRET", "dev-secret-change-me").encode()
#Hàm băm cho mật khẩu 
def hash_pw(pw: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(8).hex()
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 20000).hex()
    return f"{salt}${h}"
#Băm mật khẩu nhập vào rồi so sánh
def check_pw(pw: str, stored: str) -> bool:
    salt = stored.split("$")[0]
    return hmac.compare_digest(hash_pw(pw, salt), stored)
#Mã hóa tên đăng nhập và hạn dùng trong 8 giờ
def make_token(sub: str, role: str, ttl: int = 8 * 3600) -> str:
    body = base64.urlsafe_b64encode(
        json.dumps({"sub": sub, "role": role, "exp": int(time.time()) + ttl}).encode()
    ).decode()
    sig = hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"
# Xác định sự chỉnh sửa
def verify_token(tok: str):
    try:
        body, sig = tok.rsplit(".", 1)
        good = hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
        return data if data["exp"] > time.time() else None
    except Exception:
        return None
