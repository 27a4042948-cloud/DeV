"""Tạo bảng (chỉ dùng cho DynamoDB Local/moto) và nạp dữ liệu mô phỏng.
  python -m app.bootstrap --create --seed      # local
  python -m app.bootstrap --seed               # lên stack AWS (bảng do SAM tạo)"""
import argparse, os
from . import auth, repo
from .schema import TABLES
from .seed import build, demo_password


def create_tables():
    client = repo.res().meta.client
    existing = set(client.list_tables()["TableNames"])
    for name, spec in TABLES.items():
        full = repo.tn(name)
        if full in existing: continue
        attrs, gsis = {spec["key"]: "S"}, []
        for iname, h, r in spec["gsis"]:
            attrs[h] = "S"; ks = [{"AttributeName": h, "KeyType": "HASH"}]
            if r: attrs[r] = "S"; ks.append({"AttributeName": r, "KeyType": "RANGE"})
            gsis.append({"IndexName": iname, "KeySchema": ks, "Projection": {"ProjectionType": "ALL"}})
        kw = dict(TableName=full, KeySchema=[{"AttributeName": spec["key"], "KeyType": "HASH"}], BillingMode="PAY_PER_REQUEST",
                  AttributeDefinitions=[{"AttributeName": a, "AttributeType": t} for a, t in attrs.items()])
        if gsis: kw["GlobalSecondaryIndexes"] = gsis
        client.create_table(**kw)
        client.get_waiter("table_exists").wait(TableName=full)


def wipe():
    for name, spec in TABLES.items():
        t = repo.T(name)
        with t.batch_writer() as bw:
            for it in repo.scan(name): bw.delete_item(Key={spec["key"]: it[spec["key"]]})


def seed(wipe_first=False):
    if wipe_first: wipe()
    d = build()
    data = {"Users": d["users"].values(), "Vehicles": d["vehicles"].values(), "Sessions": d["sessions"].values(),
            "Transactions": d["transactions"].values(), "Alerts": d["alerts"].values(), "Notifications": d["notifications"], "Locks": d["locks"]}
    for name, items in data.items():
        with repo.T(name).batch_writer() as bw:
            for it in items: bw.put_item(Item=repo._ddb(it))


def seed_cognito():
    """Tạo tài khoản demo trong Cognito User Pool (cần USER_POOL_ID) và gán nhóm admin/staff/student."""
    pool, idp = os.environ["USER_POOL_ID"], auth.idp()
    for u in repo.scan("Users"):
        name = u["username"]
        try:
            idp.admin_create_user(UserPoolId=pool, Username=name, MessageAction="SUPPRESS", UserAttributes=[{"Name": "name", "Value": u["full_name"]}])
        except idp.exceptions.UsernameExistsException:
            pass
        idp.admin_set_user_password(UserPoolId=pool, Username=name, Password=demo_password(name), Permanent=True)
        idp.admin_add_user_to_group(UserPoolId=pool, Username=name, GroupName=u["role"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--create", action="store_true"); p.add_argument("--seed", action="store_true"); p.add_argument("--wipe", action="store_true"); p.add_argument("--seed-cognito", action="store_true")
    a = p.parse_args()
    if a.create: create_tables(); print("Đã tạo bảng")
    if a.seed: seed(a.wipe); print("Đã nạp dữ liệu mô phỏng")
    if a.seed_cognito: seed_cognito(); print("Đã tạo tài khoản demo trong Cognito")