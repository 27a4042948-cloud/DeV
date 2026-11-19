import os, random, re, time, uuid, datetime as dt
import boto3
from botocore.config import Config
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import auth, notify, ocr, repo
from .config import FEE, ZONES
from .util import norm, fmt_plate, now

app = FastAPI(title="SmartPark Campus API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Tiện ích 
def fail(status, code, msg):
    raise HTTPException(status, {"code": code, "message": msg})
#tạo  người dùng trên cognito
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
    aid = f"AL-{int(time.time() * 1000)}"
    repo.put_alert({"id": aid, "type": typ, "level": level, "message": msg, "ts": now().isoformat(), "username": username, "status": "open"})
    notify.event("alert", type=typ, level=level, message=msg, username=username)
    if level == "danger":  # sự cố nghiêm trọng -> báo quản trị qua SNS
        notify.publish(f"SmartPark cảnh báo {typ}", msg)
#tình tran gj khu vực đỗ xe 
def zone_status(active=None):
    active = repo.active_sessions() if active is None else active
    out = []
    for z in ZONES:
        occ = sorted(int(s["slot"].split("-")[1]) for s in active if s["zone"] == z["id"])
        out.append({**z, "used": len(occ), "free": z["capacity"] - len(occ), "occupied": occ, "percent": round(len(occ) * 100 / z["capacity"])})
    return out
#tính số phút ghi nhận thời gian gửi
def mins_since(iso):
    return int((now() - dt.datetime.fromisoformat(iso)).total_seconds() // 60)
#tìm phiên đỗ của người dùng
def my_active(username):
    return next((s for s in repo.active_sessions() if s["username"] == username), None)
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
    if not 7 <= len(plate) <= 10: fail(422, "BAD_PLATE", "Biển số không hợp lệ")
    if repo.get_vehicle(plate): fail(409, "PLATE_EXISTS", "Biển số đã được đăng ký")
    if repo.get_user(un): fail(409, "USER_EXISTS", "Tên đăng nhập đã tồn tại")
    try:
        extra = auth.create_account(un, b.password, b.full_name.strip())
    except auth.AuthError as e:
        fail(e.status, e.code, e.msg)
    user = {"username": un, "role": "student", "full_name": b.full_name.strip(), "balance": 0, "created_at": now().isoformat(), **extra}
    try:
        repo.put_user(user)
        repo.put_vehicle({"plate": plate, "owner": un, "model": b.model, "color": ""})
    except repo.Exists:
        fail(409, "PLATE_EXISTS", "Tên đăng nhập hoặc biển số đã tồn tại")
    return {"token": auth.login(un, b.password), "user": pub(user)}

#sinh viên 
@app.get("/api/me")
def me(u=Depends(need())):
    vs = [{**v, "display": fmt_plate(v["plate"])} for v in repo.vehicles_of(u["username"])]
    return {"user": pub(u), "vehicles": vs, "active_session": my_active(u["username"])}

@app.get("/api/zones")
def zones(u=Depends(need())):
    zs = zone_status()
    best = max(zs, key=lambda z: z["free"])
    return {"zones": zs, "recommended": best["id"] if best["free"] else None}

@app.get("/api/notifications")
def notifications(u=Depends(need())):
    return sorted(repo.notifications(), key=lambda n: n["ts"], reverse=True)[:5]

@app.get("/api/me/car")
def my_car(u=Depends(need("student"))):
    s = my_active(u["username"])
    if not s:
        return {"session": None}
    z = next(z for z in ZONES if z["id"] == s["zone"])
    return {"session": {**s, "plate_display": fmt_plate(s["plate"]), "minutes": mins_since(s["entry_time"]), "est_fee": FEE,
                        "zone_name": z["name"], "zone_lat": z["lat"], "zone_lng": z["lng"]}}

class Loc(BaseModel):
    lat: float
    lng: float
    note: str = ""

@app.post("/api/me/car/location")
def set_location(b: Loc, u=Depends(need("student"))):
    s = my_active(u["username"])
    if not s: fail(404, "NO_ACTIVE_SESSION", "Xe của bạn hiện chưa gửi trong bãi")
    loc = {"lat": b.lat, "lng": b.lng, "note": b.note, "ts": now().isoformat()}
    try:
        repo.set_location(s["id"], loc)
    except repo.NotActive:
        fail(404, "NO_ACTIVE_SESSION", "Xe của bạn hiện chưa gửi trong bãi")
    return loc

class Topup(BaseModel):
    amount: int

@app.post("/api/me/topup")
def topup(b: Topup, u=Depends(need("student"))):
    if not 10000 <= b.amount <= 500000:
        fail(422, "BAD_AMOUNT", "Số tiền nạp từ 10.000đ đến 500.000đ")
    tx = repo.settle(u["username"], b.amount, f"{u['username']}-{uuid.uuid4().hex[:8]}", "Nạp ví (mô phỏng)")
    return {"balance": tx["balance_after"], "transaction": tx}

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
    if not 7 <= len(p) <= 10: fail(422, "BAD_PLATE", "Biển số không hợp lệ")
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
    zone: str | None = None

class Exit(BaseModel):
    plate: str
    card_id: str | None = None  # mã SV trên thẻ, để đối chiếu

@app.post("/api/gate/entry")
def gate_entry(b: Entry, st=Depends(need("staff", "admin"))):
    plate = norm(b.plate)
    v = repo.get_vehicle(plate)
    if not v:
        raise_alert("UNREGISTERED_PLATE", "warning", f"Xe biển {fmt_plate(plate)} chưa đăng ký tài khoản")
        fail(404, "UNREGISTERED_PLATE", f"Biển số {fmt_plate(plate)} chưa được đăng ký")
    active = repo.active_sessions()
    if any(s["plate"] == plate for s in active):
        fail(409, "ALREADY_INSIDE", "Xe này đã có phiên gửi đang mở")
    owner = repo.get_user(v["owner"])
    if owner["balance"] < FEE:
        raise_alert("INSUFFICIENT_BALANCE", "warning", f"{owner['username']} không đủ số dư để vào bãi ({fmt_plate(plate)})", owner["username"])
        fail(402, "INSUFFICIENT_BALANCE", f"Số dư {owner['balance']:,}đ không đủ (tối thiểu {FEE:,}đ)")
    zs = zone_status(active)
    if b.zone:  # nhân viên chọn khu
        z = next((z for z in zs if z["id"] == b.zone), None)
        if not z or z["free"] == 0: fail(409, "ZONE_FULL", f"Khu {b.zone} đã đầy")
    else:  # Smart Allocation: chọn khu còn nhiều chỗ nhất
        z = max(zs, key=lambda z: z["free"])
        if z["free"] == 0: fail(409, "LOT_FULL", "Bãi xe đã đầy")
    slot = next(i for i in range(1, z["capacity"] + 1) if i not in z["occupied"])
    s = {"id": f"S-{uuid.uuid4().hex[:8]}", "plate": plate, "username": owner["username"], "zone": z["id"], "slot": f"{z['id']}-{slot}",
         "entry_time": now().isoformat(), "exit_time": None, "fee": None, "status": "active", "location": None}
    repo.put_session(s)
    notify.event("entry", plate=plate, zone=z["id"], slot=s["slot"], user=owner["username"])
    return {"session": s, "owner": owner["full_name"], "message": f"Cho vào {z['name']} – chỗ {z['id']}-{slot}"}

@app.post("/api/gate/exit")
def gate_exit(b: Exit, st=Depends(need("staff", "admin"))):
    plate = norm(b.plate)
    s = next((x for x in repo.active_sessions() if x["plate"] == plate), None)
    if not s:
        fail(404, "NO_ACTIVE_SESSION", f"Không có phiên gửi đang mở cho biển {fmt_plate(plate)}")
    if b.card_id and b.card_id.strip().lower() != s["username"]:
        raise_alert("PLATE_MISMATCH", "danger", f"Biển {fmt_plate(plate)} không khớp thẻ {b.card_id}", s["username"])
        fail(409, "PLATE_MISMATCH", "Biển số không khớp thẻ sinh viên – giữ xe, chuyển quản lý xác minh")
    owner = repo.get_user(s["username"])
    try:
        tx = repo.settle(owner["username"], -FEE, s["id"], f"Phí gửi xe {fmt_plate(plate)}", session_id=s["id"])
    except repo.Insufficient as e:
        raise_alert("INSUFFICIENT_BALANCE", "warning", f"{owner['username']} không đủ số dư để ra bãi ({fmt_plate(plate)})", owner["username"])
        fail(402, "INSUFFICIENT_BALANCE", f"Số dư {e.balance:,}đ không đủ phí {FEE:,}đ – yêu cầu nạp thêm")
    except repo.Duplicate:
        raise_alert("DUPLICATE_TXN", "info", f"Đã chặn yêu cầu trừ phí trùng cho phiên {s['id']}", s["username"])
        fail(409, "DUPLICATE_TXN", "Giao dịch của phiên này đã được xử lý")
    except repo.NotActive:
        fail(404, "NO_ACTIVE_SESSION", "Phiên gửi xe đã được đóng")
    except repo.Conflict:
        fail(409, "CONFLICT", "Hệ thống đang bận, vui lòng thử lại")
    s.update(status="completed", exit_time=tx["ts"], fee=FEE)
    notify.event("exit", plate=plate, fee=FEE, user=owner["username"], balance=tx["balance_after"])
    return {"session": s, "owner": owner["full_name"], "balance": tx["balance_after"], "message": f"Đã trừ {FEE:,}đ – số dư còn {tx['balance_after']:,}đ"}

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
             "balance": users[v["owner"]]["balance"], "inside": v["plate"] in inside} for v in repo.all_vehicles() if v["owner"] in users]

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
    zs = zone_status([s for s in sessions if s["status"] == "active"])
    studs = repo.students()
    return {
        "parked": sum(z["used"] for z in zs), "capacity": sum(z["capacity"] for z in zs),
        "entries_today": cnt[today.isoformat()], "revenue_today": rev[today.isoformat()],
        "open_alerts": sum(a["status"] == "open" for a in repo.all_alerts()), "students": len(studs),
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
    return [{**pub(u), "plates": plates.get(u["username"], []), "inside": u["username"] in inside} for u in repo.students()]

class Announce(BaseModel):
    title: str
    message: str

@app.post("/api/admin/announce")
def announce(b: Announce, a=Depends(need("admin"))):
    n = {"id": f"N-{int(time.time() * 1000)}", "title": b.title, "message": b.message, "ts": now().isoformat()}
    repo.put_notification(n)
    notify.publish(f"SmartPark: {b.title}", b.message)  # SNS: gửi email/SMS cho người đã đăng ký topic
    return n

@app.post("/api/admin/reset-demo")
def reset_demo(a=Depends(need("admin"))):
    if os.environ.get("ALLOW_RESET", "1") != "1":
        fail(403, "FORBIDDEN", "Chức năng reset bị tắt ở môi trường này")
    from .bootstrap import seed
    seed(wipe_first=True)
    return {"ok": True}

try:  # AWS Lambda: handler = Mangum(app)
    from mangum import Mangum
    handler = Mangum(app, lifespan="off")
except ImportError:
    pass
