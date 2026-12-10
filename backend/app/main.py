import math, os, re, time, uuid, datetime as dt
import boto3
from botocore.config import Config
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import auth, notify, ocr, repo
from .config import FEE, ZONES
from .util import norm, norm_card, fmt_plate, now, valid_plate, vnd

app = FastAPI(title="SmartPark Campus API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Tiện ích 
def fail(status, code, msg):
    raise HTTPException(status, {"code": code, "message": msg})
# Kiểm tra đăng nhập và quyền (dùng cho từng API)
def need(*roles):
    def dep(request: Request):
        ident = auth.identity(request)
        if not ident:
            fail(401, "UNAUTHORIZED", "Phiên đăng nhập hết hạn, vui lòng đăng nhập lại")
        username, role = ident
        u = repo.get_user(username)
        if not u and auth.mode() == "cognito":  # tài khoản tạo thẳng trên Cognito -> tự tạo hồ sơ ví
            u = {"username": username, "role": role, "full_name": username, "balance": 0, "created_at": now().isoformat()}
            try: repo.put_user(u)
            except repo.Exists: u = repo.get_user(username)
        if not u:
            fail(401, "UNAUTHORIZED", "Tài khoản không tồn tại")
        if role: u = {**u, "role": role}  # nhóm Cognito là nguồn quyền chính
        if roles and u["role"] not in roles:
            fail(403, "FORBIDDEN", "Bạn không có quyền thực hiện chức năng này")
        return u
    return dep
# bỏ trường password 
def pub(u):
    return {k: v for k, v in u.items() if k != "password"}
#ghi nhận cảnh báo 
def raise_alert(typ, level, msg, username=None):
    aid = f"AL-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
    repo.put_alert({"id": aid, "type": typ, "level": level, "message": msg, "ts": now().isoformat(), "username": username, "status": "open"})
    notify.event("alert", type=typ, level=level, message=msg, username=username)
    if level == "danger":  # sự cố nghiêm trọng -> báo quản trị qua SNS
        notify.publish(f"SmartPark cảnh báo {typ}", msg)
# tình trạng khu vực: sức chứa và số lượng xe (đọc từ bộ đếm)
def zone_status():
    out = []
    for z in ZONES:
        used = max(0, repo.zone_count(z["id"]))
        out.append({**z, "used": used, "free": max(0, z["capacity"] - used), "percent": round(used * 100 / z["capacity"])})
    return out
def zone_of(zid):
    return next((z for z in ZONES if z["id"] == zid), None)
# khu gần toạ độ GPS nhất và khoảng cách (mét)
def nearest_zone(lat, lng):
    def meters(z):
        x = math.radians(z["lng"] - lng) * math.cos(math.radians((z["lat"] + lat) / 2))
        return 6371000 * math.hypot(x, math.radians(z["lat"] - lat))
    z = min(ZONES, key=meters)
    return z, meters(z)
#tính số phút ghi nhận thời gian gửi
def mins_since(iso):
    return int((now() - dt.datetime.fromisoformat(iso)).total_seconds() // 60)
# các phiên đang mở của người dùng (một người có thể gửi nhiều xe)
def my_active(username):
    return [s for s in repo.active_sessions() if s["username"] == username]
#  xác thực
class Login(BaseModel):
    username: str
    password: str

class Register(BaseModel):
    username: str
    password: str
    full_name: str
    plate: str
    model: str = ""

@app.post("/api/auth/login")
def login(b: Login):
    un = b.username.strip().lower()
    token = auth.login(un, b.password)
    if not token:
        fail(401, "BAD_LOGIN", "Sai tên đăng nhập hoặc mật khẩu")
    u = repo.get_user(un) or {"username": un, "role": "student", "full_name": un, "balance": 0}
    return {"token": token, "user": pub(u)}


@app.post("/api/auth/register")
def register(b: Register):
    un, plate = b.username.strip().lower(), norm(b.plate)
    if not re.fullmatch(r"[a-z0-9_]{3,20}", un): fail(422, "BAD_USERNAME", "Tên đăng nhập 3–20 ký tự (chữ thường, số, _)")
    if len(b.password) < 6: fail(422, "WEAK_PASSWORD", "Mật khẩu tối thiểu 6 ký tự")
    name = b.full_name.strip()
    if not 2 <= len(name) <= 60: fail(422, "BAD_NAME", "Họ tên từ 2 đến 60 ký tự")
    if not valid_plate(plate): fail(422, "BAD_PLATE", "Biển số không hợp lệ")
    if repo.get_vehicle(plate): fail(409, "PLATE_EXISTS", "Biển số đã được đăng ký")
    if repo.get_user(un): fail(409, "USER_EXISTS", "Tên đăng nhập đã tồn tại")
    try:
        extra = auth.create_account(un, b.password, name)
    except auth.AuthError as e:
        fail(e.status, e.code, e.msg)
    user = {"username": un, "role": "student", "full_name": name, "balance": 0, "created_at": now().isoformat(), **extra}
    try:
        repo.create_student(user, {"plate": plate, "owner": un, "model": b.model[:40], "color": ""})
    except repo.Exists:
        auth.delete_account(un)
        fail(409, "PLATE_EXISTS", "Tên đăng nhập hoặc biển số đã tồn tại")
    return {"token": auth.login(un, b.password), "user": pub(user)}

#sinh viên 
@app.get("/api/me")
def me(u=Depends(need())):
    vs = [{**v, "display": fmt_plate(v["plate"])} for v in repo.vehicles_of(u["username"])]
    return {"user": pub(u), "vehicles": vs, "active_sessions": my_active(u["username"])}

@app.get("/api/zones")
def zones(u=Depends(need())):
    zs = zone_status()
    best = max(zs, key=lambda z: z["free"])
    return {"zones": zs, "recommended": best["id"] if best["free"] else None, "fee": FEE}

@app.get("/api/notifications")
def notifications(u=Depends(need())):
    return sorted(repo.notifications(), key=lambda n: n["ts"], reverse=True)[:5]

@app.get("/api/me/car")
def my_car(u=Depends(need("student"))):
    return {"sessions": [{**s, "plate_display": fmt_plate(s["plate"]), "minutes": mins_since(s["entry_time"]), "est_fee": FEE,
                          "zone_name": zone_of(s["zone"])["name"]} for s in my_active(u["username"])]}

MAX_GPS_ERROR, MAX_ZONE_DISTANCE = 50, 150  # mét – nên hiệu chỉnh sau khi đo tại bãi

class Loc(BaseModel):
    session_id: str
    zone: str | None = None  # chọn khu thủ công
    row: str = Field("", max_length=40)  # dãy / mô tả thêm
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    accuracy: float | None = Field(None, ge=0)

@app.post("/api/me/car/location")
def set_location(b: Loc, u=Depends(need("student"))):
    s = repo.get_session(b.session_id)
    if not s or s["username"] != u["username"] or s["status"] != "active":
        fail(404, "NO_ACTIVE_SESSION", "Xe của bạn hiện chưa gửi trong bãi")
    if (b.lat is None) != (b.lng is None): fail(422, "BAD_LOCATION", "Toạ độ GPS không đầy đủ")
    if b.zone:
        z, source = zone_of(b.zone), "manual"
        if not z: fail(422, "BAD_ZONE", "Khu không tồn tại")
    elif b.lat is not None:
        if b.accuracy is not None and b.accuracy > MAX_GPS_ERROR:
            fail(422, "GPS_WEAK", "GPS đang kém chính xác, hãy chọn khu thủ công")
        z, distance = nearest_zone(b.lat, b.lng)
        source = "gps"
        if distance > MAX_ZONE_DISTANCE: fail(422, "OUT_OF_RANGE", "Bạn đang ở ngoài khu gửi xe, hãy chọn khu thủ công")
    else:
        fail(422, "NO_LOCATION", "Hãy bật GPS hoặc chọn khu")
    loc = {"zone": z["id"], "row": b.row.strip(), "lat": b.lat, "lng": b.lng, "source": source, "ts": now().isoformat()}
    try:
        repo.update_location(s, z["id"], loc, z["capacity"])
    except repo.NotActive:
        fail(409, "SESSION_CHANGED", "Phiên gửi xe vừa thay đổi, hãy tải lại")
    except repo.ZoneFull:
        fail(409, "ZONE_FULL", f"{z['name']} đã đủ số lượng, hãy kiểm tra lại khu")
    except repo.Conflict:
        fail(409, "CONFLICT", "Hệ thống đang bận, vui lòng thử lại")
    return {**loc, "zone_name": z["name"]}

class Topup(BaseModel):
    amount: int
    request_id: str = Field(pattern=r"^[A-Za-z0-9-]{8,40}$")  # mỗi lần bấm nạp một mã, gửi lại không bị cộng đôi

@app.post("/api/me/topup")
def topup(b: Topup, u=Depends(need("student"))):
    if not 10000 <= b.amount <= 500000:
        fail(422, "BAD_AMOUNT", "Số tiền nạp từ 10.000đ đến 500.000đ")
    ref = f"{u['username']}-{b.request_id}"
    try:
        tx = repo.settle(u["username"], b.amount, ref, "Nạp ví (mô phỏng)")
    except repo.Duplicate:
        tx = repo.get("Transactions", id=f"T-topup-{ref}")
    except repo.Conflict:
        fail(409, "CONFLICT", "Hệ thống đang bận, vui lòng thử lại")
    return {"balance": repo.get_user(u["username"])["balance"], "transaction": tx}

@app.get("/api/me/transactions")
def my_tx(u=Depends(need("student"))):
    return repo.txs_of(u["username"])

@app.get("/api/me/sessions")
def my_sessions(u=Depends(need("student"))):
    return [{**s, "plate_display": fmt_plate(s["plate"])} for s in repo.sessions_of(u["username"])]

class Vehicle(BaseModel):
    plate: str
    model: str = ""

@app.post("/api/me/vehicles")
def add_vehicle(b: Vehicle, u=Depends(need("student"))):
    p = norm(b.plate)
    if not valid_plate(p): fail(422, "BAD_PLATE", "Biển số không hợp lệ")
    if len(repo.vehicles_of(u["username"])) >= 3: fail(409, "LIMIT", "Tối đa 3 xe / tài khoản")
    v = {"plate": p, "owner": u["username"], "model": b.model, "color": ""}
    try:
        repo.put_vehicle(v)
    except repo.Exists:
        fail(409, "PLATE_EXISTS", "Biển số đã được đăng ký")
    return v


# nhân viên
MAX_IMAGE = 5_000_000

class CaptureIn(BaseModel):
    filename: str = ""
    content_type: str = "image/jpeg"
    direction: str = "entry"

@app.post("/api/gate/captures")
def new_capture(b: CaptureIn, st=Depends(need("staff", "admin"))):
    """Bước 1: tạo bản ghi nhận diện + cấp nơi tải ảnh lên.
    AWS: presigned POST lên S3 -> S3 kích hoạt Lambda OCR. Local: gửi thẳng ảnh vào API."""
    cid = uuid.uuid4().hex[:12]
    cap = {"id": cid, "status": "pending", "direction": b.direction, "hint": b.filename, "created_by": st["username"],
           "ts": now().isoformat(), "provider": ocr.provider_name(), "expires_at": int(time.time()) + 7 * 86400}
    bucket = os.environ.get("IMAGE_BUCKET")
    if bucket:
        key = f"gate/{cid}.jpg"
        s3 = boto3.client("s3", region_name=repo.region(), config=Config(signature_version="s3v4"))
        post = s3.generate_presigned_post(bucket, key, Fields={"Content-Type": b.content_type},
                                          Conditions=[["content-length-range", 1, MAX_IMAGE], {"Content-Type": b.content_type}], ExpiresIn=300)
        upload = {"mode": "s3", "url": post["url"], "fields": post["fields"]}
        cap["image_key"] = key
    else:
        upload = {"mode": "api", "url": f"/api/gate/captures/{cid}/image"}
    repo.put_capture(cap)
    return {"id": cid, "upload": upload}

@app.put("/api/gate/captures/{cid}/image")
async def put_capture_image(cid: str, request: Request, st=Depends(need("staff", "admin"))):
    """Chỉ dùng khi chạy local (không có S3)."""
    if os.environ.get("IMAGE_BUCKET"): fail(400, "USE_S3", "Hãy tải ảnh lên S3 theo upload.url")
    body = await request.body()
    if not body or len(body) > MAX_IMAGE: fail(413, "BAD_IMAGE", "Ảnh rỗng hoặc lớn hơn 5MB")
    if not repo.get_capture(cid): fail(404, "NOT_FOUND", "Không tìm thấy phiên nhận diện")
    ocr.process_capture(cid, body)
    return {"ok": True}

@app.get("/api/gate/captures/{cid}")
def get_capture(cid: str, st=Depends(need("staff", "admin"))):
    c = repo.get_capture(cid)
    if not c: fail(404, "NOT_FOUND", "Không tìm thấy phiên nhận diện")
    return {**c, "display": fmt_plate(c["plate"]) if c.get("plate") else None}

class Entry(BaseModel):
    plate: str
    card_id: str  # mã đọc từ thẻ từ
    zone: str | None = None

class Exit(BaseModel):
    plate: str
    card_id: str

def read_card(raw, plate):
    """Trả về chủ thẻ; thẻ trống hoặc lạ thì chặn."""
    card = norm_card(raw)
    if not card: fail(422, "CARD_REQUIRED", "Vui lòng quẹt thẻ từ")
    owner = repo.user_by_card(card)
    if not owner:
        raise_alert("UNKNOWN_CARD", "danger", f"Thẻ không hợp lệ đi cùng biển {fmt_plate(plate)}")
        fail(404, "UNKNOWN_CARD", "Thẻ chưa được cấp hoặc đã bị thu hồi")
    return owner

def must_match(owner, expected, plate):
    if owner["username"] != expected:
        raise_alert("PLATE_MISMATCH", "danger", f"Biển {fmt_plate(plate)} (của {expected}) đi cùng thẻ của {owner['username']}", expected)
        fail(409, "PLATE_MISMATCH", "Thẻ và biển số không khớp – giữ xe, chuyển quản lý xác minh")

@app.post("/api/gate/entry")
def gate_entry(b: Entry, st=Depends(need("staff", "admin"))):
    plate = norm(b.plate)
    v = repo.get_vehicle(plate)
    if not v:
        raise_alert("UNREGISTERED_PLATE", "warning", f"Xe biển {fmt_plate(plate)} chưa đăng ký tài khoản")
        fail(404, "UNREGISTERED_PLATE", f"Biển số {fmt_plate(plate)} chưa được đăng ký")
    owner = read_card(b.card_id, plate)
    must_match(owner, v["owner"], plate)
    if repo.session_by_plate(plate):
        fail(409, "ALREADY_INSIDE", "Xe này đã có phiên gửi đang mở")
    if owner["balance"] < FEE:
        raise_alert("INSUFFICIENT_BALANCE", "warning", f"{owner['username']} không đủ số dư để vào bãi ({fmt_plate(plate)})", owner["username"])
        fail(402, "INSUFFICIENT_BALANCE", f"Số dư {vnd(owner['balance'])} không đủ (tối thiểu {vnd(FEE)})")
    if b.zone:  # nhân viên chọn khu
        z = zone_of(b.zone)
        if not z: fail(422, "BAD_ZONE", "Khu không tồn tại")
        choices = [z]
    else:  # Smart Allocation: ưu tiên khu còn nhiều chỗ nhất
        choices = sorted(zone_status(), key=lambda z: z["free"], reverse=True)
    for z in choices:
        s = {"id": f"S-{uuid.uuid4().hex[:8]}", "plate": plate, "username": owner["username"], "zone": z["id"],
             "entry_time": now().isoformat(), "exit_time": None, "fee": None, "status": "active", "location": None}
        try:
            repo.open_session(s, z["capacity"])
        except repo.ZoneFull:
            continue
        except repo.AlreadyInside:
            fail(409, "ALREADY_INSIDE", "Xe này đã có phiên gửi đang mở")
        except repo.Conflict:
            fail(409, "CONFLICT", "Hệ thống đang bận, vui lòng thử lại")
        notify.event("entry", plate=plate, zone=z["id"], user=owner["username"])
        name = zone_of(z["id"])["name"]
        return {"session": s, "owner": owner["full_name"], "message": f"Cho vào {name}"}
    fail(409, "ZONE_FULL" if b.zone else "LOT_FULL", "Khu đã chọn đã đầy" if b.zone else "Bãi xe đã đầy")

@app.post("/api/gate/exit")
def gate_exit(b: Exit, st=Depends(need("staff", "admin"))):
    plate = norm(b.plate)
    s = repo.session_by_plate(plate)
    if not s:
        raise_alert("NO_ACTIVE_SESSION", "warning", f"Xe ra nhưng không có phiên gửi: {fmt_plate(plate)}")
        fail(404, "NO_ACTIVE_SESSION", f"Không có phiên gửi đang mở cho biển {fmt_plate(plate)}")
    must_match(read_card(b.card_id, plate), s["username"], plate)
    owner = repo.get_user(s["username"])
    try:
        tx = repo.settle(owner["username"], -FEE, s["id"], f"Phí gửi xe {fmt_plate(plate)}", session_id=s["id"])
    except repo.Insufficient as e:
        raise_alert("INSUFFICIENT_BALANCE", "warning", f"{owner['username']} không đủ số dư để ra bãi ({fmt_plate(plate)})", owner["username"])
        fail(402, "INSUFFICIENT_BALANCE", f"Số dư {vnd(e.balance)} không đủ phí {vnd(FEE)} – yêu cầu nạp thêm")
    except repo.Duplicate:
        raise_alert("DUPLICATE_TXN", "info", f"Đã chặn yêu cầu trừ phí trùng cho phiên {s['id']}", s["username"])
        fail(409, "DUPLICATE_TXN", "Giao dịch của phiên này đã được xử lý")
    except repo.NotActive:
        fail(404, "NO_ACTIVE_SESSION", "Phiên gửi xe đã được đóng")
    except repo.Conflict:
        fail(409, "CONFLICT", "Hệ thống đang bận, vui lòng thử lại")
    s.update(status="completed", exit_time=tx["ts"], fee=FEE)
    notify.event("exit", plate=plate, fee=FEE, user=owner["username"], balance=tx["balance_after"])
    return {"session": s, "owner": owner["full_name"], "message": f"Đã trừ {vnd(FEE)} – số dư còn {vnd(tx['balance_after'])}"}

@app.get("/api/gate/lookup")
def gate_lookup(plate: str, card_id: str = "", st=Depends(need("staff", "admin"))):
    """Cho màn hình cổng xem trước kết quả đối chiếu. Quyết định cuối cùng vẫn nằm ở /gate/entry và /gate/exit."""
    p, card = norm(plate), norm_card(card_id)
    v, s = repo.get_vehicle(p), repo.session_by_plate(p)
    uname = v["owner"] if v else (s["username"] if s else None)
    out = {"plate": p, "display": fmt_plate(p), "registered": bool(v), "fee": FEE, "card": "none", "owner": None, "session": None}
    if uname:
        o = repo.get_user(uname)
        out["owner"] = {"username": o["username"], "name": o["full_name"], "balance": o["balance"], "model": (v or {}).get("model", "")}
    if card:
        holder = repo.user_by_card(card)
        out["card"] = "unknown" if not holder else ("match" if holder["username"] == uname else "mismatch")
    if s:
        out["session"] = {"entry_time": s["entry_time"], "zone": s["zone"], "zone_name": (zone_of(s["zone"]) or {}).get("name", s["zone"]),
                          "minutes": mins_since(s["entry_time"])}
    return out

@app.get("/api/gate/alerts")
def gate_alerts(st=Depends(need("staff", "admin"))):
    rows = [a for a in repo.all_alerts() if a["status"] == "open"]
    return sorted(rows, key=lambda x: x["ts"], reverse=True)[:10]

@app.get("/api/gate/recent")
def gate_recent(st=Depends(need("staff", "admin"))):
    names = {}
    out = []
    for s in repo.recent_sessions(15):
        if s["username"] not in names: names[s["username"]] = repo.get_user(s["username"])["full_name"]
        out.append({**s, "plate_display": fmt_plate(s["plate"]), "owner": names[s["username"]]})
    return out

@app.get("/api/gate/vehicles")
def gate_vehicles(st=Depends(need("staff", "admin"))):
    users = {u["username"]: u for u in repo.students()}
    inside = {s["plate"] for s in repo.active_sessions()}
    return [{"plate": v["plate"], "display": fmt_plate(v["plate"]), "owner": v["owner"], "name": users[v["owner"]]["full_name"],
             "balance": users[v["owner"]]["balance"], "card_id": users[v["owner"]].get("card_id"), "inside": v["plate"] in inside} for v in repo.all_vehicles() if v["owner"] in users]

# quản trị 
@app.get("/api/admin/stats")
def stats(a=Depends(need("admin"))):
    today = now().date()
    days = [(today - dt.timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    rev, cnt = {x: 0 for x in days}, {x: 0 for x in days}
    for t in repo.all_txs():
        if t["type"] == "fee" and t["ts"][:10] in rev: rev[t["ts"][:10]] += -t["amount"]
    hours, sessions = [0] * 24, repo.all_sessions()
    for s in sessions:
        hours[int(s["entry_time"][11:13])] += 1
        if s["entry_time"][:10] in cnt: cnt[s["entry_time"][:10]] += 1
    zs = zone_status()
    alerts = repo.all_alerts()
    today_s = today.isoformat()
    studs = repo.students()
    return {
        "parked": sum(z["used"] for z in zs), "capacity": sum(z["capacity"] for z in zs),
        "entries_today": cnt[today.isoformat()], "revenue_today": rev[today.isoformat()],
        "open_alerts": sum(a["status"] == "open" for a in alerts), "students": len(studs), "fee": FEE,
        "total_balance": sum(u["balance"] for u in studs),
        "paid_today": sum(t["type"] == "fee" and t["ts"][:10] == today_s for t in repo.all_txs()),
        "failed_today": sum(a["type"] == "INSUFFICIENT_BALANCE" and a["ts"][:10] == today_s for a in alerts),
        "low_balance": sum(u["balance"] < FEE for u in studs), "peak_hour": hours.index(max(hours)),
        "zones": [{k: z[k] for k in ("id", "name", "capacity", "used", "free", "percent")} for z in zs],
        "revenue_7d": [{"date": x, "value": rev[x]} for x in days], "entries_7d": [{"date": x, "value": cnt[x]} for x in days],
        "hourly": hours,
    }

@app.get("/api/admin/alerts")
def alerts(a=Depends(need("admin"))):
    return sorted(repo.all_alerts(), key=lambda x: x["ts"], reverse=True)[:100]

@app.post("/api/admin/alerts/{aid}/resolve")
def resolve(aid: str, a=Depends(need("admin"))):
    al = repo.resolve_alert(aid)
    if not al: fail(404, "NOT_FOUND", "Không tìm thấy cảnh báo")
    return al

@app.get("/api/admin/users")
def users(a=Depends(need("admin"))):
    plates, inside = {}, {s["username"] for s in repo.active_sessions()}
    for v in repo.all_vehicles(): plates.setdefault(v["owner"], []).append(fmt_plate(v["plate"]))
    # card_id luôn có mặt (None nếu chưa cấp thẻ) để frontend không phải đoán trường có tồn tại hay không
    return [{**pub(u), "card_id": u.get("card_id"), "plates": plates.get(u["username"], []), "inside": u["username"] in inside} for u in repo.students()]

@app.get("/api/admin/sessions")
def admin_sessions(a=Depends(need("admin"))):
    names = {u["username"]: u["full_name"] for u in repo.scan("Users")}
    rows = sorted(repo.all_sessions(), key=lambda s: s["entry_time"], reverse=True)[:200]
    return [{**s, "plate_display": fmt_plate(s["plate"]), "owner": names.get(s["username"], s["username"]),
             "zone_name": (zone_of(s["zone"]) or {}).get("name", s["zone"])} for s in rows]

@app.get("/api/admin/transactions")
def admin_transactions(a=Depends(need("admin"))):
    names = {u["username"]: u["full_name"] for u in repo.scan("Users")}
    rows = sorted(repo.all_txs(), key=lambda t: t["ts"], reverse=True)[:200]
    return [{**t, "owner": names.get(t["username"], t["username"])} for t in rows]

class Card(BaseModel):
    card_id: str = ""  # để trống = thu hồi thẻ

@app.post("/api/admin/users/{username}/card")
def set_card(username: str, b: Card, a=Depends(need("admin"))):
    u = repo.get_user(username)
    if not u or u["role"] != "student": fail(404, "NOT_FOUND", "Không tìm thấy sinh viên")
    card = norm_card(b.card_id) or None
    if card and not 4 <= len(card) <= 32: fail(422, "BAD_CARD", "Mã thẻ từ 4 đến 32 ký tự")
    try:
        repo.assign_card(username, card)
    except repo.CardTaken:
        fail(409, "CARD_TAKEN", "Thẻ này đã cấp cho người khác")
    except repo.Conflict:
        fail(409, "CONFLICT", "Hệ thống đang bận, vui lòng thử lại")
    return {"username": username, "card_id": card}

class Announce(BaseModel):
    title: str
    message: str

@app.post("/api/admin/announce")
def announce(b: Announce, a=Depends(need("admin"))):
    n = {"id": f"N-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}", "title": b.title, "message": b.message, "ts": now().isoformat()}
    repo.put_notification(n)
    notify.publish(f"SmartPark: {b.title}", b.message)  # SNS: gửi email/SMS cho người đã đăng ký topic
    return n

@app.post("/api/admin/reset-demo")
def reset_demo(a=Depends(need("admin"))):
    if os.environ.get("ALLOW_RESET", "0") != "1":
        fail(403, "FORBIDDEN", "Chức năng reset bị tắt ở môi trường này")
    from .bootstrap import seed
    seed(wipe_first=True)
    return {"ok": True}

try:  # AWS Lambda: handler = Mangum(app)
    from mangum import Mangum
    handler = Mangum(app, lifespan="off")
except ImportError:
    pass