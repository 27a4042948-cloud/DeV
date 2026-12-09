"""Lớp truy cập DynamoDB bằng boto3. Chạy được với DynamoDB Local, moto và DynamoDB thật
(đổi bằng biến môi trường DYNAMODB_ENDPOINT / TABLE_PREFIX)."""
import os
import time
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from .util import now


class Exists(Exception): ...
class Duplicate(Exception): ...      # giao dịch đã tồn tại -> chống trừ tiền trùng
class NotActive(Exception): ...      # phiên gửi xe không còn mở
class Conflict(Exception): ...       # tranh chấp ghi liên tiếp
class AlreadyInside(Exception): ...  # biển số đang có phiên mở
class ZoneFull(Exception): ...
class CardTaken(Exception): ...      # thẻ đã cấp cho người khác
class Insufficient(Exception):
    def __init__(self, balance): self.balance = balance

_res = None

def res():
    global _res
    if _res is None:
        _res = boto3.resource(
            "dynamodb",
            region_name=region(),
            endpoint_url=os.environ.get("DYNAMODB_ENDPOINT") or None,
        )
    return _res

def reset_clients():
    global _res
    _res = None

def tn(name):
    return os.environ.get("TABLE_PREFIX", "smartpark-") + name

def T(name):
    return res().Table(tn(name))

def _ddb(o):  # float -> Decimal (boto3 không nhận float)
    if isinstance(o, float): return Decimal(str(o))
    if isinstance(o, dict): return {k: _ddb(v) for k, v in o.items()}
    if isinstance(o, list): return [_ddb(v) for v in o]
    return o

def clean(o):  # Decimal -> int/float để trả JSON
    if isinstance(o, Decimal): return int(o) if o == o.to_integral_value() else float(o)
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list): return [clean(v) for v in o]
    return o

def get(name, **key):
    return clean(T(name).get_item(Key=key).get("Item"))

def put(name, item, unique=None):
    kw = {"ConditionExpression": f"attribute_not_exists({unique})"} if unique else {}
    try:
        T(name).put_item(Item=_ddb(item), **kw)
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException": raise Exists()
        raise

def scan(name):
    t = T(name); r = t.scan(); items = r["Items"]
    while "LastEvaluatedKey" in r:
        r = t.scan(ExclusiveStartKey=r["LastEvaluatedKey"]); items += r["Items"]
    return clean(items)

def query(name, index, key, value, desc=True, limit=None):
    kw = {"IndexName": index, "KeyConditionExpression": Key(key).eq(value), "ScanIndexForward": not desc}
    if limit: kw["Limit"] = limit
    t = T(name); r = t.query(**kw); items = r["Items"]
    while "LastEvaluatedKey" in r and (not limit or len(items) < limit):
        r = t.query(ExclusiveStartKey=r["LastEvaluatedKey"], **kw); items += r["Items"]
    return clean(items[:limit] if limit else items)

# nghiệp vụ 
def get_user(un): return get("Users", username=un)
def put_user(u): put("Users", u, unique="username")
def students(): return [u for u in scan("Users") if u["role"] == "student"]

def get_vehicle(plate): return get("Vehicles", plate=plate)
def put_vehicle(v): put("Vehicles", v, unique="plate")
def vehicles_of(owner): return query("Vehicles", "by_owner", "owner", owner)
def all_vehicles(): return scan("Vehicles")

def active_sessions(): return query("Sessions", "by_status", "status", "active")
def put_session(s): put("Sessions", s, unique="id")
def sessions_of(un, limit=60): return query("Sessions", "by_user", "username", un, limit=limit)
def all_sessions(): return scan("Sessions")

def recent_sessions(n=15):
    rows = query("Sessions", "by_status", "status", "active", limit=n) + query("Sessions", "by_status", "status", "completed", limit=n)
    return sorted(rows, key=lambda s: s["exit_time"] or s["entry_time"], reverse=True)[:n]

def txs_of(un, limit=60): return query("Transactions", "by_user", "username", un, limit=limit)
def all_txs(): return scan("Transactions")

def get_session(sid): return clean(T("Sessions").get_item(Key={"id": sid}, ConsistentRead=True).get("Item"))

def put_alert(a): put("Alerts", a)
def all_alerts(): return scan("Alerts")
def resolve_alert(aid):
    try:
        return clean(T("Alerts").update_item(Key={"id": aid}, UpdateExpression="SET #s = :r", ConditionExpression="attribute_exists(id)",
                     ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":r": "resolved"}, ReturnValues="ALL_NEW")["Attributes"])
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException": return None
        raise

def put_capture(c): put("Captures", c, unique="id")
def get_capture(cid): return get("Captures", id=cid)
def update_capture(cid, **f):
    names = {f"#k{i}": k for i, k in enumerate(f)}
    vals = {f":v{i}": _ddb(v) for i, v in enumerate(f.values())}
    T("Captures").update_item(Key={"id": cid}, UpdateExpression="SET " + ", ".join(f"#k{i} = :v{i}" for i in range(len(f))),
                              ExpressionAttributeNames=names, ExpressionAttributeValues=vals)


def region():
    return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-southeast-1"


def put_notification(n): put("Notifications", n)
def notifications(): return scan("Notifications")


# ---- khoá và bộ đếm (bảng Locks) ----
def get_lock(lid):
    return clean(T("Locks").get_item(Key={"id": lid}, ConsistentRead=True).get("Item"))

def zone_count(zid):
    return (get_lock(f"ZONE#{zid}") or {}).get("used", 0)

def user_by_card(card):
    l = get_lock(f"CARD#{card}")
    return get_user(l["ref"]) if l else None

def session_by_plate(plate):
    l = get_lock(f"PLATE#{plate}")
    return get_session(l["ref"]) if l else None

def _new(table, item, key="id"):
    """Put chỉ thành công khi khoá chưa tồn tại."""
    return {"Put": {"TableName": tn(table), "Item": _ddb(item), "ConditionExpression": f"attribute_not_exists({key})"}}

def _zone(zid, delta, capacity=None):
    """Tăng/giảm số xe của khu; có capacity thì từ chối khi khu đã đầy."""
    u = {"TableName": tn("Locks"), "Key": {"id": f"ZONE#{zid}"}, "UpdateExpression": "ADD #u :d",
         "ExpressionAttributeNames": {"#u": "used"}, "ExpressionAttributeValues": {":d": delta}}
    if capacity is not None:
        u["ConditionExpression"] = "attribute_not_exists(#u) OR #u < :cap"
        u["ExpressionAttributeValues"][":cap"] = capacity
    return {"Update": u}

def _transact(items):
    """Ghi tất cả hoặc không ghi gì. Trả None nếu thành công, ngược lại trả danh sách mã lỗi theo thứ tự items."""
    try:
        res().meta.client.transact_write_items(TransactItems=items)
    except ClientError as e:
        if e.response["Error"]["Code"] != "TransactionCanceledException": raise
        return [r.get("Code") for r in e.response.get("CancellationReasons", [])]
    return None

def _failed(codes, i):
    return len(codes) > i and codes[i] == "ConditionalCheckFailed"

def open_session(s, capacity):
    """Mở phiên: khoá biển số + tạo phiên + tăng bộ đếm khu trong MỘT transaction."""
    items = [_new("Locks", {"id": f"PLATE#{s['plate']}", "ref": s["id"]}), _new("Sessions", s), _zone(s["zone"], 1, capacity)]
    for i in range(5):
        codes = _transact(items)
        if codes is None: return
        if _failed(codes, 0): raise AlreadyInside()
        if _failed(codes, 2): raise ZoneFull()
        time.sleep(0.05 * (i + 1))  # tranh chấp với giao dịch khác -> thử lại
    raise Conflict()

def update_location(s, zone, loc, capacity):
    """Lưu vị trí; nếu sinh viên đỗ ở khu khác khu được xếp thì chuyển số đếm sang khu đó."""
    up = {"TableName": tn("Sessions"), "Key": {"id": s["id"]}, "UpdateExpression": "SET #z = :n, #l = :l",
          "ConditionExpression": "#s = :a AND #z = :o", "ExpressionAttributeNames": {"#z": "zone", "#l": "location", "#s": "status"},
          "ExpressionAttributeValues": {":n": zone, ":o": s["zone"], ":a": "active", ":l": _ddb(loc)}}
    items = [{"Update": up}]
    if zone != s["zone"]: items += [_zone(s["zone"], -1), _zone(zone, 1, capacity)]
    codes = _transact(items)
    if codes is None: return
    if _failed(codes, 0): raise NotActive()
    if _failed(codes, 2): raise ZoneFull()
    raise Conflict()

def create_student(user, vehicle):
    """Tạo hồ sơ và xe cùng lúc, không để lại tài khoản thiếu xe."""
    if _transact([_new("Users", user, "username"), _new("Vehicles", vehicle, "plate")]) is not None:
        raise Exists()

def assign_card(username, card):
    """Cấp, đổi hoặc thu hồi (card=None) thẻ từ."""
    old = get_user(username).get("card_id")
    if card == old: return
    up = {"TableName": tn("Users"), "Key": {"username": username}, "ExpressionAttributeNames": {"#c": "card_id"}}
    vals = {}
    if card: up["UpdateExpression"] = "SET #c = :n"; vals[":n"] = card
    else: up["UpdateExpression"] = "REMOVE #c"
    if old: up["ConditionExpression"] = "#c = :o"; vals[":o"] = old
    else: up["ConditionExpression"] = "attribute_not_exists(#c)"
    if vals: up["ExpressionAttributeValues"] = vals
    items = [{"Update": up}]
    if card: items.append(_new("Locks", {"id": f"CARD#{card}", "ref": username}))
    if old: items.append({"Delete": {"TableName": tn("Locks"), "Key": {"id": f"CARD#{old}"}}})
    codes = _transact(items)
    if codes is None: return
    if card and _failed(codes, 1): raise CardTaken()
    raise Conflict()

def settle(username, delta, ref, note, session_id=None):
    """Cộng/trừ ví + ghi giao dịch (+ đóng phiên, mở khoá biển số, giảm bộ đếm khu) trong MỘT transaction.
    - Giao dịch có điều kiện attribute_not_exists -> cùng một ref không bao giờ được tính 2 lần.
    - Số dư có điều kiện balance = giá trị vừa đọc (khoá lạc quan). Ví không được âm."""
    typ = "fee" if delta < 0 else "topup"
    for i in range(5):
        u = get_user(username); old = u["balance"]; new = old + delta
        if get("Transactions", id=f"T-{typ}-{ref}"): raise Duplicate()
        if new < 0: raise Insufficient(old)
        ts = now().isoformat()
        tx = {"id": f"T-{typ}-{ref}", "username": username, "type": typ, "amount": delta, "ts": ts, "note": note, "balance_after": new}
        items = [
            {"Update": {"TableName": tn("Users"), "Key": {"username": username}, "UpdateExpression": "SET #b = :n",
                        "ConditionExpression": "#b = :o", "ExpressionAttributeNames": {"#b": "balance"},
                        "ExpressionAttributeValues": {":n": new, ":o": old}}},
            _new("Transactions", tx),
        ]
        if session_id:
            s = get_session(session_id)
            items += [
                {"Update": {"TableName": tn("Sessions"), "Key": {"id": session_id},
                            "UpdateExpression": "SET #s = :c, exit_time = :t, fee = :f", "ConditionExpression": "#s = :a AND #z = :z",
                            "ExpressionAttributeNames": {"#s": "status", "#z": "zone"},
                            "ExpressionAttributeValues": {":c": "completed", ":t": ts, ":f": -delta, ":a": "active", ":z": s["zone"]}}},
                {"Delete": {"TableName": tn("Locks"), "Key": {"id": f"PLATE#{s['plate']}"}}},
                _zone(s["zone"], -1),
            ]
        codes = _transact(items)
        if codes is None: return tx
        if _failed(codes, 1): raise Duplicate()
        if session_id and _failed(codes, 2) and get_session(session_id)["status"] != "active": raise NotActive()
        time.sleep(0.05 * (i + 1))  # số dư/khu vừa đổi -> đọc lại và thử tiếp
    raise Conflict()