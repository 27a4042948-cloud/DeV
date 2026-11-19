"""Chế độ AUTH_MODE=cognito: đăng nhập qua Cognito (moto) và đường đi qua Lambda handler với claims của API Gateway."""
import json, os, types
import boto3, pytest
from fastapi.testclient import TestClient
from app import auth, bootstrap, repo
from app.main import app, handler

c = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def cognito():
    old = {k: os.environ.get(k) for k in ("AUTH_MODE", "USER_POOL_ID", "USER_POOL_CLIENT_ID")}
    auth.reset()
    idp = boto3.client("cognito-idp", region_name="ap-southeast-1")
    lenient = {"PasswordPolicy": {"MinimumLength": 6, "RequireUppercase": False, "RequireLowercase": False, "RequireNumbers": False, "RequireSymbols": False}}
    pool = idp.create_user_pool(PoolName="t", Policies=lenient)["UserPool"]["Id"]   # giống template.yaml
    client = idp.create_user_pool_client(UserPoolId=pool, ClientName="web", ExplicitAuthFlows=["ALLOW_USER_PASSWORD_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"])["UserPoolClient"]["ClientId"]
    for g in ("admin", "staff", "student"):
        idp.create_group(UserPoolId=pool, GroupName=g)
    os.environ.update(AUTH_MODE="cognito", USER_POOL_ID=pool, USER_POOL_CLIENT_ID=client)
    try:
        bootstrap.seed_cognito()
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        auth.reset()


def lambda_call(method, path, claims=None, body=None):
    """Giả lập sự kiện API Gateway HTTP API v2 (đã qua JWT authorizer) gọi vào Lambda."""
    ctx = {"accountId": "1", "apiId": "x", "domainName": "x.execute-api.ap-southeast-1.amazonaws.com", "domainPrefix": "x",
           "http": {"method": method, "path": path, "protocol": "HTTP/1.1", "sourceIp": "1.2.3.4", "userAgent": "t"},
           "requestId": "r", "routeKey": "ANY /{proxy+}", "stage": "$default", "time": "01/Jan/2026:00:00:00 +0000", "timeEpoch": 0}
    if claims: ctx["authorizer"] = {"jwt": {"claims": claims, "scopes": None}}
    ev = {"version": "2.0", "routeKey": "ANY /{proxy+}", "rawPath": path, "rawQueryString": "", "headers": {"content-type": "application/json"},
          "requestContext": ctx, "body": json.dumps(body) if body else None, "isBase64Encoded": False}
    r = handler(ev, types.SimpleNamespace(function_name="f", aws_request_id="r"))
    return r["statusCode"], json.loads(r["body"])


def test_login_through_cognito():
    r = c.post("/api/auth/login", json={"username": "sv001", "password": "123456"})
    assert r.status_code == 200 and r.json()["token"] and r.json()["user"]["username"] == "sv001"
    assert c.post("/api/auth/login", json={"username": "sv001", "password": "sai-mat-khau"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "khongco", "password": "123456"}).status_code == 401


def test_register_creates_cognito_user_and_profile():
    r = c.post("/api/auth/register", json={"username": "cog01", "password": "matkhau1", "full_name": "Cognito Test", "plate": "29B200001"})
    assert r.status_code == 200 and r.json()["token"]
    assert repo.get_user("cog01")["balance"] == 0 and "password" not in repo.get_user("cog01")  # không lưu mật khẩu ở DynamoDB
    assert c.post("/api/auth/login", json={"username": "cog01", "password": "matkhau1"}).status_code == 200
    assert c.post("/api/auth/register", json={"username": "cog01", "password": "matkhau1", "full_name": "X", "plate": "29B200002"}).status_code == 409


def test_without_claims_is_401():
    # Không có claims từ API Gateway thì không ai là "đã đăng nhập", dù có gửi header Authorization giả
    assert lambda_call("GET", "/api/me")[0] == 401
    r = c.get("/api/me", headers={"Authorization": "Bearer fake"})
    assert r.status_code == 401


def test_roles_come_from_cognito_groups():
    stu = {"username": "sv001", "cognito:groups": "[student]"}
    adm = {"username": "admin", "cognito:groups": "[admin]"}
    assert lambda_call("GET", "/api/me", stu)[0] == 200
    assert lambda_call("GET", "/api/admin/stats", stu)[0] == 403
    code, body = lambda_call("GET", "/api/admin/stats", adm)
    assert code == 200 and body["capacity"] == 90
