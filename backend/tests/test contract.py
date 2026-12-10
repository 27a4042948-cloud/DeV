"""Kiểm tra "hợp đồng" giữa frontend và backend.
Mỗi dòng gọi một API mà frontend gọi, bằng đúng vai trò, rồi kiểm tra các trường mà frontend đọc từ kết quả.
Chạy:  python test_contract.py     (cần: pip install -r requirements-dev.txt)"""
import os, sys, random
sys.path.insert(0, "."); sys.dont_write_bytecode = True
os.environ.update(AWS_ACCESS_KEY_ID="x", AWS_SECRET_ACCESS_KEY="x", AWS_DEFAULT_REGION="ap-southeast-1")
for k in ("AUTH_MODE", "ALLOW_RESET", "SMARTPARK_SECRET", "DYNAMODB_ENDPOINT", "IMAGE_BUCKET", "OCR_PROVIDER"): os.environ.pop(k, None)
from moto import mock_aws
mock_aws().start()
from fastapi.testclient import TestClient
from app import main, repo, bootstrap
bootstrap.create_tables(); bootstrap.seed()
random.seed(1)
c = TestClient(main.app)

def H(u, p="123456"): return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": p}).json()["token"]}
AD, ST = H("admin", "admin123"), H("staff", "staff123")
fails = 0
def has(obj, keys):
    """Trả về danh sách khoá còn thiếu. Khoá 'a.b' nghĩa là obj['a']['b']; obj là list thì kiểm tra phần tử đầu."""
    if isinstance(obj, list):
        if not obj: return []
        obj = obj[0]
    miss = []
    for k in keys:
        cur = obj
        for part in k.split("."):
            if isinstance(cur, list): cur = cur[0] if cur else {}
            if not isinstance(cur, dict) or part not in cur: miss.append(k); break
            cur = cur[part]
    return miss
def check(name, r, keys=(), status=200):
    global fails
    miss = has(r.json(), keys) if r.status_code == 200 and keys else []
    good = r.status_code == status and not miss
    fails += not good
    print(("PASS " if good else "FAIL ") + name, "" if good else f"-> HTTP {r.status_code} thiếu {miss} {r.text[:120]}")
    return r.json() if r.status_code == 200 else None

# ---- Đăng nhập / đăng ký (Login.jsx)
check("POST /auth/login", c.post("/api/auth/login", json={"username": "sv001", "password": "123456"}), ["token", "user.role", "user.full_name"])
check("POST /auth/login sai mật khẩu", c.post("/api/auth/login", json={"username": "sv001", "password": "x"}), status=401)
reg = check("POST /auth/register", c.post("/api/auth/register", json={"username": "moi_01", "password": "123456", "full_name": "Nguyen Moi", "plate": "29-MĐ1 123.45", "model": "Xe máy điện"}), ["token", "user.role", "user.balance"])

# ---- Sinh viên (Student.jsx). Chuẩn bị: cho 1 xe vào qua cổng
inside = {s["username"] for s in repo.active_sessions()}
u = next(f"sv{i:03d}" for i in range(1, 39) if f"sv{i:03d}" not in inside)
repo.T("Users").update_item(Key={"username": u}, UpdateExpression="SET balance=:b", ExpressionAttributeValues={":b": 50000})
plate, card = repo.vehicles_of(u)[0]["plate"], repo.get_user(u)["card_id"]
S = H(u)
check("POST /gate/entry", c.post("/api/gate/entry", json={"plate": plate, "card_id": card, "zone": None}, headers=ST), ["session.id", "owner", "message"])
check("GET /me", c.get("/api/me", headers=S), ["user.full_name", "user.balance", "user.username", "user.card_id", "vehicles.plate", "vehicles.display", "vehicles.model"])
z = check("GET /zones", c.get("/api/zones", headers=S), ["zones.id", "zones.name", "zones.capacity", "zones.used", "zones.free", "zones.percent", "recommended", "fee"])
car = check("GET /me/car", c.get("/api/me/car", headers=S), ["sessions.id", "sessions.plate_display", "sessions.entry_time", "sessions.zone", "sessions.zone_name", "sessions.minutes", "sessions.est_fee"])
check("GET /notifications", c.get("/api/notifications", headers=S), ["id", "title", "message", "ts"])
check("GET /me/transactions", c.get("/api/me/transactions", headers=S), ["id", "note", "ts", "amount", "type"])
check("GET /me/sessions", c.get("/api/me/sessions", headers=S), ["id", "plate_display", "entry_time", "exit_time", "zone", "status", "fee"])
check("POST /me/topup (request_id như frontend)", c.post("/api/me/topup", json={"amount": 50000, "request_id": "1765350000000-ab12cd34"}, headers=S), ["balance", "transaction.id"])
check("POST /me/vehicles", c.post("/api/me/vehicles", json={"plate": "29X1-123.45", "model": "Xe máy"}, headers=S), ["plate"])
sid = car["sessions"][0]["id"]
r = check("POST /me/car/location (chọn khu thủ công)", c.post("/api/me/car/location", json={"session_id": sid, "row": "gần cột 4", "zone": "B"}, headers=S), ["zone", "source", "ts", "row"])
zc = main.ZONES[2]
check("POST /me/car/location (GPS)", c.post("/api/me/car/location", json={"session_id": sid, "row": "", "lat": zc["lat"], "lng": zc["lng"], "accuracy": 12.5}, headers=S), ["zone", "lat", "lng", "source"])
check("GET /me/car có vị trí đã lưu", c.get("/api/me/car", headers=S), ["sessions.location.ts", "sessions.location.source", "sessions.location.row"])

# ---- Nhân viên (Staff.jsx + api.js)
check("GET /gate/lookup", c.get("/api/gate/lookup", params={"plate": "29B1-123.45", "card_id": card}, headers=ST), ["registered", "card", "fee", "display"])
look = c.get("/api/gate/lookup", params={"plate": plate, "card_id": card}, headers=ST).json()
miss = has(look, ["owner.name", "owner.balance", "owner.model", "session.entry_time", "session.zone_name", "session.minutes"])
fails += bool(miss); print(("FAIL " if miss else "PASS ") + "GET /gate/lookup (xe đang trong bãi)", miss or "")
check("GET /gate/recent", c.get("/api/gate/recent", headers=ST), ["id", "plate_display", "owner", "zone", "status", "entry_time", "exit_time", "fee"])
check("GET /gate/vehicles", c.get("/api/gate/vehicles", headers=ST), ["plate", "display", "name", "balance", "card_id", "inside"])
check("GET /gate/alerts", c.get("/api/gate/alerts", headers=ST), ["id", "level", "type", "message", "ts"])
# Luồng ảnh biển số (api.js uploadCapture): tạo bản ghi -> PUT ảnh -> hỏi kết quả
cap = check("POST /gate/captures", c.post("/api/gate/captures", json={"filename": "29B1-123.45.jpg", "content_type": "image/jpeg", "direction": "entry"}, headers=ST), ["id", "upload.mode", "upload.url"])
put = c.put(cap["upload"]["url"], content=b"\xff\xd8fake", headers={**ST, "Content-Type": "image/jpeg"})
check("PUT /gate/captures/{id}/image", put, ["ok"])
got = check("GET /gate/captures/{id}", c.get(f"/api/gate/captures/{cap['id']}", headers=ST), ["status", "confidence", "provider", "display", "registered"])
print("     (kết quả OCR mô phỏng:", got and {k: got.get(k) for k in ("status", "display", "confidence")}, ")")
check("POST /gate/exit", c.post("/api/gate/exit", json={"plate": plate, "card_id": card}, headers=ST), ["session.id", "owner", "message"])

# ---- Quản trị (Admin.jsx)
check("GET /admin/stats", c.get("/api/admin/stats", headers=AD), ["parked", "capacity", "entries_today", "revenue_today", "open_alerts", "students", "low_balance", "peak_hour", "zones.percent", "zones.free",
                                                               "revenue_7d.date", "revenue_7d.value", "hourly", "total_balance", "paid_today", "failed_today", "fee"])
al = check("GET /admin/alerts", c.get("/api/admin/alerts", headers=AD), ["id", "level", "type", "message", "ts", "status", "username"])
check("GET /admin/users", c.get("/api/admin/users", headers=AD), ["username", "full_name", "plates", "card_id", "balance", "inside"])
check("GET /admin/sessions", c.get("/api/admin/sessions", headers=AD), ["id", "plate_display", "plate", "owner", "entry_time", "exit_time", "zone", "zone_name", "fee", "status"])
check("GET /admin/transactions", c.get("/api/admin/transactions", headers=AD), ["id", "ts", "owner", "username", "note", "amount", "balance_after", "type"])
check("POST /admin/alerts/{id}/resolve", c.post(f"/api/admin/alerts/{al[0]['id']}/resolve", headers=AD), ["status"])
check("POST /admin/users/{u}/card", c.post(f"/api/admin/users/{u}/card", json={"card_id": "NEWCARD1"}, headers=AD), ["card_id"])
check("POST /admin/announce", c.post("/api/admin/announce", json={"title": "Thử", "message": "Nội dung"}, headers=AD), ["id", "title"])
check("POST /admin/reset-demo (mặc định tắt)", c.post("/api/admin/reset-demo", headers=AD), status=403)

# ---- Phân quyền: đúng vai trò mới gọi được
check("sinh viên gọi /admin/stats", c.get("/api/admin/stats", headers=S), status=403)
check("sinh viên gọi /gate/lookup", c.get("/api/gate/lookup", params={"plate": plate}, headers=S), status=403)
check("nhân viên gọi /me/car", c.get("/api/me/car", headers=ST), status=403)
check("không có token", c.get("/api/me"), status=401)
print("so loi:", fails)
sys.exit(1 if fails else 0)