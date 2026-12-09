"""Xác thực. AUTH_MODE=local: token tự ký (chạy máy cá nhân). AUTH_MODE=cognito: Amazon Cognito.
Ở chế độ Cognito, API Gateway (JWT authorizer) đã kiểm tra chữ ký token; Lambda chỉ đọc claims."""
import os
import boto3
from botocore.exceptions import ClientError
from . import repo
from .security import check_pw, hash_pw, make_token, verify_token

ROLE_ORDER = ["admin", "staff", "student"]
#Phản hồi lỗi
class AuthError(Exception):
    def __init__(self, status, code, msg):
        self.status, self.code, self.msg = status, code, msg
#Trả phản hồi về local hoặc cognito
def mode():
    return os.environ.get("AUTH_MODE", "local")
_idp = None
#Tạo và giữ lại kết nối tới Cognito
def idp():
    global _idp
    if _idp is None:
        _idp = boto3.client("cognito-idp", region_name=repo.region(), endpoint_url=os.environ.get("COGNITO_ENDPOINT") or None)
    return _idp
#Xoá kết nối Cognito đã lưu tạm (dùng khi test)
def reset():
    global _idp
    _idp = None
#So sánh tài khoản mật khẩu khi nhập ở dạng băm
def login(username: str, password: str):
    """Trả về token hoặc None nếu sai thông tin."""
    if mode() == "local":
        u = repo.get_user(username)
        return make_token(u["username"], u["role"]) if u and check_pw(password, u["password"]) else None
    try:
        r = idp().initiate_auth(AuthFlow="USER_PASSWORD_AUTH", ClientId=os.environ["USER_POOL_CLIENT_ID"],
                                AuthParameters={"USERNAME": username, "PASSWORD": password})
        return r["AuthenticationResult"]["AccessToken"]
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NotAuthorizedException", "UserNotFoundException", "InvalidParameterException"):
            return None
        raise
    except KeyError:  # Cognito yêu cầu bước thử thách (đổi mật khẩu...) – ngoài phạm vi demo
        return None
#tạo tải khoản
def create_account(username: str, password: str, full_name: str) -> dict:
    """Tạo tài khoản sinh viên. Trả về các trường bổ sung cho hồ sơ DynamoDB."""
    if mode() == "local":
        return {"password": hash_pw(password)}
    pool = os.environ["USER_POOL_ID"]
    try:
        idp().admin_create_user(UserPoolId=pool, Username=username, MessageAction="SUPPRESS",
                                UserAttributes=[{"Name": "name", "Value": full_name}])
        idp().admin_set_user_password(UserPoolId=pool, Username=username, Password=password, Permanent=True)
        idp().admin_add_user_to_group(UserPoolId=pool, Username=username, GroupName="student")
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "UsernameExistsException": raise AuthError(409, "USER_EXISTS", "Tên đăng nhập đã tồn tại")
        if code == "InvalidPasswordException": raise AuthError(422, "WEAK_PASSWORD", "Mật khẩu chưa đạt yêu cầu")
        raise
    return {}
#Hoàn tác tài khoản Cognito khi không lưu được hồ sơ
def delete_account(username: str):
    if mode() != "local":
        idp().admin_delete_user(UserPoolId=os.environ["USER_POOL_ID"], Username=username)
#Đọc danh sách nhóm
def _groups(raw):
    if isinstance(raw, list): return [str(x) for x in raw]
    return [g for g in str(raw or "").strip("[]").replace(",", " ").split() if g]
#Xác định người gọi API từ token
def identity(request):
    """Trả về (username, role|None) hoặc None nếu chưa đăng nhập."""
    if mode() == "local":
        claims = verify_token((request.headers.get("authorization") or "").removeprefix("Bearer "))
        return (claims["sub"], None) if claims else None
    ev = request.scope.get("aws.event") or {}
    claims = ((ev.get("requestContext") or {}).get("authorizer") or {}).get("jwt", {}).get("claims") or {}
    username = claims.get("username") or claims.get("cognito:username")
    if not username: return None
    groups = _groups(claims.get("cognito:groups"))
    return username, next((r for r in ROLE_ORDER if r in groups), "student")