import pytest
from fastapi.testclient import TestClient
from app import repo
from app.main import app

c = TestClient(app)


def auth(u, p):
    r = c.post("/api/auth/login", json={"username": u, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def free_vehicle():
    busy = {s["plate"] for s in repo.active_sessions()}
    for v in repo.all_vehicles():
        if v["plate"] not in busy and repo.get_user(v["owner"])["balance"] >= 3000:
            return v["plate"], v["owner"]


def balance(u): return repo.get_user(u)["balance"]


def test_login():
    assert c.post("/api/auth/login", json={"username": "admin", "password": "sai"}).status_code == 401
    auth("admin", "admin123")


def test_roles():
    assert c.get("/api/admin/stats", headers=auth("sv001", "123456")).status_code == 403
    assert c.get("/api/admin/stats", headers=auth("admin", "admin123")).status_code == 200
    assert c.get("/api/zones").status_code == 401


def test_entry_exit_charges_once():
    st = auth("staff", "staff123"); plate, owner = free_vehicle()
    before = balance(owner)
    assert c.post("/api/gate/entry", json={"plate": plate}, headers=st).status_code == 200
    assert c.post("/api/gate/entry", json={"plate": plate}, headers=st).status_code == 409  # đã ở trong bãi
    r = c.post("/api/gate/exit", json={"plate": plate, "card_id": owner}, headers=st)
    assert r.status_code == 200, r.text
    assert balance(owner) == before - 3000
    assert c.post("/api/gate/exit", json={"plate": plate}, headers=st).status_code == 404  # không trừ lần 2
    assert balance(owner) == before - 3000

def test_duplicate_settlement_blocked_by_condition():
    st = auth("staff", "staff123"); plate, owner = free_vehicle()
    c.post("/api/gate/entry", json={"plate": plate}, headers=st)
    sid = next(s["id"] for s in repo.active_sessions() if s["plate"] == plate)
    before = balance(owner)
    repo.settle(owner, -3000, sid, "lần 1", session_id=sid)
    with pytest.raises(repo.Duplicate):
        repo.settle(owner, -3000, sid, "lần 2 (trùng)")
    assert balance(owner) == before - 3000

def test_plate_mismatch_and_unregistered():
    st = auth("staff", "staff123"); plate, owner = free_vehicle()
    c.post("/api/gate/entry", json={"plate": plate}, headers=st)
    r = c.post("/api/gate/exit", json={"plate": plate, "card_id": "sv_khac"}, headers=st)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "PLATE_MISMATCH"
    assert c.post("/api/gate/entry", json={"plate": "29Z999999"}, headers=st).json()["detail"]["code"] == "UNREGISTERED_PLATE"

def test_insufficient_balance_then_topup():
    r = c.post("/api/auth/register", json={"username": "moi01", "password": "123456", "full_name": "Test", "plate": "29A100001"})
    assert r.status_code == 200
    st = auth("staff", "staff123")
    assert c.post("/api/gate/entry", json={"plate": "29A100001"}, headers=st).status_code == 402
    me = auth("moi01", "123456")
    assert c.post("/api/me/topup", json={"amount": 50000}, headers=me).json()["balance"] == 50000
    assert c.post("/api/gate/entry", json={"plate": "29A100001"}, headers=st).status_code == 200
    assert c.post("/api/auth/register", json={"username": "moi01", "password": "123456", "full_name": "T", "plate": "29A100002"}).status_code == 409

def test_location_and_stats():
    st = auth("staff", "staff123"); plate, owner = free_vehicle()
    c.post("/api/gate/entry", json={"plate": plate}, headers=st)
    sv = auth(owner, "123456")
    assert c.post("/api/me/car/location", json={"lat": 21.0, "lng": 105.8}, headers=sv).status_code == 200
    assert c.get("/api/me/car", headers=sv).json()["session"]["location"]["lat"] == 21.0
    s = c.get("/api/admin/stats", headers=auth("admin", "admin123")).json()
    assert s["capacity"] == 90 and len(s["hourly"]) == 24
    assert len(c.get("/api/gate/recent", headers=st).json()) == 15
