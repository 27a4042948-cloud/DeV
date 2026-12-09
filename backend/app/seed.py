"""Sinh dữ liệu mô phỏng: 40 sinh viên, 14 ngày lịch sử gửi xe, giao dịch ví, cảnh báo."""
import random, datetime as dt
from .security import hash_pw
from .util import now, VN

from .config import FEE, ZONES
HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi", "Đỗ", "Ngô"]
DEM = ["Văn", "Thị", "Minh", "Ngọc", "Quốc", "Thu", "Hải", "Khánh", "Đức", "Thùy"]
TEN = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Hùng", "Lan", "Linh", "Mai", "Nam", "Phúc", "Quân", "Sơn", "Trang", "Tuấn", "Vy", "Yến"]
MODELS = ["Honda Wave Alpha", "Honda Vision", "Yamaha Sirius", "Honda Air Blade", "Yamaha Exciter", "VinFast Klara"]
HOURS = [7, 7, 7, 8, 8, 9, 12, 12, 13, 13, 17, 17, 18]  # khung giờ cao điểm


def demo_password(username):
    return {"admin": "admin123", "staff": "staff123"}.get(username, "123456")


def _user(username, pw, role, name):
    return {"username": username, "password": hash_pw(pw), "role": role, "full_name": name,
            "balance": 0, "created_at": now().isoformat()}


def build():
    rng = random.Random(42)
    n = now()
    users, vehicles, sessions, txs, alerts = {}, {}, {}, {}, {}
    users["admin"] = _user("admin", "admin123", "admin", "Quản trị nhà xe")
    users["staff"] = _user("staff", "staff123", "staff", "Nhân viên trực cổng")

    def add_tx(u, typ, amt, ts, ref, note):
        users[u]["balance"] += amt
        tid = f"T-{typ}-{ref}"
        txs[tid] = {"id": tid, "username": u, "type": typ, "amount": amt, "ts": ts.isoformat(),
                    "note": note, "balance_after": users[u]["balance"]}

    def add_alert(typ, level, msg, ts, username=None, status="open"):
        aid = f"AL-{len(alerts) + 1:04d}"
        alerts[aid] = {"id": aid, "type": typ, "level": level, "message": msg, "ts": ts.isoformat(),
                       "username": username, "status": status}

    # --- 40 sinh viên, mỗi người 1 xe ---
    plates, students = set(), []
    for i in range(1, 41):
        u = f"sv{i:03d}"
        name = f"{rng.choice(HO)} {rng.choice(DEM)} {rng.choice(TEN)}"
        users[u] = _user(u, "123456", "student", name)
        while True:
            p = f"29{rng.choice('BCDEFGHK')}{rng.randint(1, 9)}{rng.randint(100, 999)}{rng.randint(10, 99)}"
            if p not in plates:
                plates.add(p); break
        vehicles[p] = {"plate": p, "owner": u, "model": rng.choice(MODELS), "color": rng.choice(["Đen", "Trắng", "Đỏ", "Xanh", "Xám"])}
        users[u]["card_id"] = f"TH{i:04d}"  # thẻ từ mô phỏng
        students.append(u)
    low = students[-2:]  # 2 sinh viên ít tiền để demo cảnh báo thiếu số dư

    # --- 14 ngày lịch sử ---
    start = (n - dt.timedelta(days=14)).replace(hour=6, minute=0)
    for u in students:
        add_tx(u, "topup", 15000 if u in low else rng.choice([60000, 80000, 100000]), start, f"init-{u}", "Nạp tiền ban đầu (mô phỏng)")
    sid = 0
    for d in range(14, 0, -1):
        day = (n - dt.timedelta(days=d)).replace(hour=0, minute=0)
        for u in students:  # tự nạp thêm khi còn ít tiền
            if u not in low and users[u]["balance"] < 9000 and rng.random() < 0.7:
                add_tx(u, "topup", 50000, day.replace(hour=6), f"{u}-{d}", "Nạp ví qua QR (mô phỏng)")
        k = rng.randint(4, 8) if day.weekday() == 6 else rng.randint(24, 34)
        picks = [(day.replace(hour=rng.choice(HOURS), minute=rng.randint(0, 59)), u) for u in rng.sample(students, k)]
        for entry, u in sorted(picks):
            plate = next(p for p, v in vehicles.items() if v["owner"] == u)
            if users[u]["balance"] < FEE:
                add_alert("INSUFFICIENT_BALANCE", "warning", f"{u} không đủ số dư để vào bãi ({plate})", entry, u, rng.choice(["open", "resolved"]))
                continue
            sid += 1
            exit_ = min(entry + dt.timedelta(minutes=rng.randint(120, 480)), day.replace(hour=22, minute=30))
            z = rng.choices(ZONES, [0.45, 0.35, 0.2])[0]
            s = f"S-{sid:05d}"
            sessions[s] = {"id": s, "plate": plate, "username": u, "zone": z["id"],
                           "entry_time": entry.isoformat(), "exit_time": exit_.isoformat(), "fee": FEE, "status": "completed", "location": None}
            add_tx(u, "fee", -FEE, exit_, s, f"Phí gửi xe {plate}")

    # --- xe đang gửi hôm nay ---
    used = {z["id"]: 0 for z in ZONES}
    for u in rng.sample([x for x in students if users[x]["balance"] >= FEE], 26):
        plate = next(p for p, v in vehicles.items() if v["owner"] == u)
        z = rng.choices(ZONES, [0.45, 0.35, 0.2])[0]
        used[z["id"]] += 1
        sid += 1
        s = f"S-{sid:05d}"
        loc = None
        if rng.random() < 0.6:
            loc = {"lat": round(z["lat"] + rng.uniform(-2e-4, 2e-4), 6), "lng": round(z["lng"] + rng.uniform(-2e-4, 2e-4), 6),
                   "zone": z["id"], "row": "", "source": "seed", "ts": n.isoformat()}
        sessions[s] = {"id": s, "plate": plate, "username": u, "zone": z["id"],
                       "entry_time": (n - dt.timedelta(minutes=rng.randint(15, 360))).isoformat(), "exit_time": None,
                       "fee": None, "status": "active", "location": loc}

    # --- cảnh báo hôm nay + thông báo ---
    add_alert("PLATE_MISMATCH", "danger", "Biển số quét ở cổng ra không khớp thẻ sinh viên sv007", n - dt.timedelta(minutes=70), "sv007")
    add_alert("DUPLICATE_TXN", "info", "Đã chặn yêu cầu trừ phí trùng cho phiên S-00100", n - dt.timedelta(minutes=45), "sv012", "resolved")
    add_alert("UNREGISTERED_PLATE", "warning", "Xe biển 29Z999999 chưa đăng ký tài khoản", n - dt.timedelta(minutes=20))
    notes = [{"id": "N-001", "title": "Cao điểm 7h–8h", "message": "Khu D2 thường đông vào 7h–8h, hãy ưu tiên Khu Sân bóng.", "ts": n.isoformat()}]
    locks = [{"id": f"CARD#{users[u]['card_id']}", "ref": u} for u in students]
    locks += [{"id": f"PLATE#{x['plate']}", "ref": x["id"]} for x in sessions.values() if x["status"] == "active"]
    locks += [{"id": f"ZONE#{k}", "used": v} for k, v in used.items()]
    return {"locks": locks, "config": {"fee": FEE}, "zones": ZONES, "users": users, "vehicles": vehicles, "sessions": sessions,
            "transactions": txs, "alerts": alerts, "notifications": notes}