import os, sys, threading
sys.path.insert(0, "."); sys.dont_write_bytecode=True
os.environ.update(AWS_ACCESS_KEY_ID="x", AWS_SECRET_ACCESS_KEY="x", AWS_DEFAULT_REGION="ap-southeast-1")
for k in ("AUTH_MODE","ALLOW_RESET","SMARTPARK_SECRET","DYNAMODB_ENDPOINT","IMAGE_BUCKET","OCR_PROVIDER"): os.environ.pop(k, None)
from moto import mock_aws
mock_aws().start()
from fastapi.testclient import TestClient
from app import main, repo, bootstrap, ocr
bootstrap.create_tables(); bootstrap.seed()
c = TestClient(main.app)
def H(u,p="123456"): return {"Authorization":"Bearer "+c.post("/api/auth/login",json={"username":u,"password":p}).json()["token"]}
AD, ST = H("admin","admin123"), H("staff","staff123")
fails=0
def ok(name, cond, extra=""):
    global fails; fails += not cond; print(("PASS " if cond else "FAIL ")+name, "" if cond else extra)
def code(r): return (r.status_code, (r.json().get("detail") or {}).get("code") if isinstance(r.json(),dict) and isinstance(r.json().get("detail"),dict) else None)
def setbal(u,v): repo.T("Users").update_item(Key={"username":u}, UpdateExpression="SET balance=:b", ExpressionAttributeValues={":b":v})
def bal(u): return repo.get_user(u)["balance"]
def info(u): return repo.vehicles_of(u)[0]["plate"], repo.get_user(u)["card_id"]
def counts_ok():
    a=repo.active_sessions(); return all(repo.zone_count(z["id"])==sum(s["zone"]==z["id"] for s in a) for z in main.ZONES)
ok("seed: bộ đếm khớp số phiên", counts_ok())
inside={s["username"] for s in repo.active_sessions()}
a,b,d=[f"sv{i:03d}" for i in range(1,39) if f"sv{i:03d}" not in inside][:3]
for u in (a,b,d): setbal(u,50000)
(pa,ca),(pb,cb),(pd,cd)=map(info,(a,b,d))
E=lambda p,card,**k: c.post("/api/gate/entry",json={"plate":p,"card_id":card,**k},headers=ST)
X=lambda p,card: c.post("/api/gate/exit",json={"plate":p,"card_id":card},headers=ST)
ok("vào thiếu thẻ bị chặn", E(pa,"").status_code==422)
ok("vào thẻ lạ", code(E(pa,"ZZZZ1"))==(404,"UNKNOWN_CARD"))
ok("vào thẻ người khác", code(E(pa,cb))==(409,"PLATE_MISMATCH"))
ok("vào đúng", E(pa,ca.lower(),zone="A").status_code==200 and counts_ok())
ok("vào trùng", code(E(pa,ca))==(409,"ALREADY_INSIDE"))
ok("ra thẻ người khác", code(X(pa,cb))==(409,"PLATE_MISMATCH"))
S=H(a); sid=c.get("/api/me/car",headers=S).json()["sessions"][0]["id"]
L=lambda **k: c.post("/api/me/car/location",json={"session_id":sid,**k},headers=S)
na,nb=repo.zone_count("A"),repo.zone_count("B")
r=L(zone="B",row="Day 3"); ok("chọn khu thủ công chuyển số đếm", r.status_code==200 and repo.zone_count("A")==na-1 and repo.zone_count("B")==nb+1 and counts_ok(), r.text)
z=main.ZONES[2]; r=L(lat=z["lat"],lng=z["lng"],accuracy=10); ok("GPS chọn khu gần nhất", r.status_code==200 and r.json()["zone"]=="C" and counts_ok(), r.text)
ok("GPS ngoài bãi", code(L(lat=10.7,lng=106.6,accuracy=10))==(422,"OUT_OF_RANGE"))
ok("GPS yếu", code(L(lat=z["lat"],lng=z["lng"],accuracy=200))==(422,"GPS_WEAK"))
ok("lat=999", L(lat=999,lng=999).status_code==422)
ok("sửa xe người khác", c.post("/api/me/car/location",json={"session_id":sid,"zone":"A"},headers=H(b)).status_code==404)
before=bal(a); ok("ra đúng, trừ 3000, đếm khớp", X(pa,ca).status_code==200 and before-bal(a)==3000 and counts_ok())
n=len(repo.all_alerts()); ok("ra không phiên có cảnh báo", X(pa,ca).status_code==404 and len(repo.all_alerts())==n+1)
setbal(b,2000); ok("không cho nợ: vào", code(E(pb,cb))==(402,"INSUFFICIENT_BALANCE"))
setbal(b,3000); E(pb,cb); setbal(b,0); ok("không cho nợ: ra", code(X(pb,cb))==(402,"INSUFFICIENT_BALANCE") and bal(b)==0 and repo.session_by_plate(pb) is not None)
T=lambda rid: c.post("/api/me/topup",json={"amount":10000,"request_id":rid},headers=H(b))
T("req-00000001"); T("req-00000001"); ok("nạp gửi lại không cộng đôi", bal(b)==10000, bal(b)); X(pb,cb)
# đồng thời: tuần tự hoá transaction như DynamoDB (moto không an toàn đa luồng)
cl=repo.res().meta.client; ot=cl.transact_write_items; tl=threading.Lock()
def tx(**kw):
    with tl: return ot(**kw)
cl.transact_write_items=tx
def race(calls, attr):
    orig=getattr(repo,attr); bar=threading.Barrier(len(calls)); seen=threading.local()
    def slow(*a):
        r=orig(*a)
        if not getattr(seen,"x",0): seen.x=1; bar.wait(5)
        return r
    setattr(repo,attr,slow); out=[None]*len(calls)
    def go(i): out[i]=calls[i]()
    ts=[threading.Thread(target=go,args=(i,)) for i in range(len(calls))]; [t.start() for t in ts]; [t.join() for t in ts]
    setattr(repo,attr,orig); return sorted(x.status_code for x in out)
setbal(d,50000); r=race([lambda:E(pd,cd)]*2,"session_by_plate"); ok("2 lệnh vào cùng lúc: 1 phiên", r==[200,409] and sum(s["plate"]==pd for s in repo.active_sessions())==1 and counts_ok(), r)
before=bal(d); r=race([lambda:X(pd,cd)]*2,"session_by_plate"); ok("2 lệnh ra cùng lúc: trừ 1 lần", r.count(200)==1 and before-bal(d)==3000 and counts_ok(), (r,before-bal(d)))
cap=main.ZONES[2]["capacity"]; orig_c=repo.zone_count("C")
repo.T("Locks").put_item(Item={"id":"ZONE#C","used":cap-1})
setbal(a,50000); setbal(d,50000); r=race([lambda:E(pa,ca,zone="C"),lambda:E(pd,cd,zone="C")],"session_by_plate")
ok("chỗ cuối cùng: chỉ 1 xe vào", r==[200,409] and repo.zone_count("C")==cap, (r,repo.zone_count("C")))
# thẻ
U=lambda u,card: c.post(f"/api/admin/users/{u}/card",json={"card_id":card},headers=AD)
ok("thẻ trùng", code(U(a,cb))==(409,"CARD_TAKEN"))
ok("đổi thẻ: thẻ cũ mất hiệu lực", U(b,"NEW123").status_code==200 and repo.user_by_card(cb) is None and repo.user_by_card("NEW123")["username"]==b)
ok("thu hồi thẻ", U(b,"").status_code==200 and repo.user_by_card("NEW123") is None)
ok("cấp lại", U(b,cb).status_code==200 and repo.user_by_card(cb)["username"]==b)
ok("nhân viên không được cấp thẻ", c.post(f"/api/admin/users/{b}/card",json={"card_id":"AAAA1"},headers=ST).status_code==403)
R=lambda **k: c.post("/api/auth/register",json={"username":"moi_01","password":"123456","full_name":"Moi","plate":"29-MĐ1 123.45",**k})
ok("biển rác", code(R(plate="ABCDEFG"))==(422,"BAD_PLATE")); ok("tên rỗng", code(R(full_name=" "))==(422,"BAD_NAME"))
op=repo.get_vehicle; repo.get_vehicle=lambda p:None; r=R(plate=pa); repo.get_vehicle=op
ok("không để tài khoản mồ côi", r.status_code==409 and repo.get_user("moi_01") is None)
ok("đăng ký xe điện biển MĐ", R().status_code==200)
U("moi_01","NEWCARD1"); setbal("moi_01",5000); ok("tài khoản mới + thẻ vào được", E("29MĐ112345","NEWCARD1").status_code==200)
ok("reset tắt mặc định", c.post("/api/admin/reset-demo",headers=AD).status_code==403)
os.environ["ALLOW_RESET"]="1"; ok("reset khi bật", c.post("/api/admin/reset-demo",headers=AD).status_code==200 and counts_ok())
for p in ("/api/admin/stats","/api/admin/users","/api/gate/alerts","/api/gate/recent","/api/gate/vehicles","/api/zones"):
    ok(p, c.get(p,headers=AD).status_code==200)
ok("OCR ảnh lạ không đoán", ocr._simulated(b"", "meo.jpg")==(None,0))
ok("OCR bỏ chữ thừa", ocr.parse_plate([("HONDA",40),("29-B1",99),("123.45",98)])==("29B112345",0.98))

# ---- API mới cho giao diện ----
setbal(a,50000); setbal(b,50000)
L=lambda p,card="": c.get("/api/gate/lookup",params={"plate":p,"card_id":card},headers=ST).json()
r=L(pa,ca); ok("lookup: thẻ khớp, chưa có phiên", r["registered"] and r["card"]=="match" and r["session"] is None and r["owner"]["balance"]==50000, r)
ok("lookup: thẻ người khác", L(pa,cb)["card"]=="mismatch"); ok("lookup: thẻ lạ", L(pa,"ZZZ999")["card"]=="unknown")
ok("lookup: biển chưa đăng ký", L("30A99999")["registered"] is False)
ok("lookup không tạo cảnh báo", (lambda n: (L("30A88888","ZZZ"), len(repo.all_alerts())==n)[1])(len(repo.all_alerts())))
E(pa,ca); r=L(pa,ca); ok("lookup: có phiên đang mở", r["session"] and r["session"]["zone_name"], r)
ok("lookup cần quyền nhân viên", c.get("/api/gate/lookup",params={"plate":pa},headers=H(a)).status_code==403)
ok("biển hiển thị 29A1-123.45", main.fmt_plate("29A112345")=="29A1-123.45" and main.fmt_plate("29A11234")=="29A1-1234")
ok("zones có fee", c.get("/api/zones",headers=AD).json()["fee"]==3000)
r=c.get("/api/admin/sessions",headers=AD).json(); ok("admin/sessions", len(r)>0 and "owner" in r[0] and "zone_name" in r[0] and "plate_display" in r[0])
r=c.get("/api/admin/transactions",headers=AD).json(); ok("admin/transactions", len(r)>0 and "owner" in r[0] and r[0]["ts"]>=r[-1]["ts"])
ok("admin API chặn sinh viên", c.get("/api/admin/sessions",headers=H(a)).status_code==403 and c.get("/api/admin/transactions",headers=ST).status_code==403)
X(pa,ca)
print("so loi:", fails)