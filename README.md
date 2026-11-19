# 🅿️ SmartPark Campus

Hệ thống quản lý & điều phối nhà xe thông minh cho Học viện Ngân hàng, xây theo kiến trúc trong đề cương: **code trên máy, chạy trên AWS Serverless**, triển khai bằng AWS SAM.

```
Trình duyệt (React) ── JWT ──► API Gateway (Cognito authorizer) ──► Lambda API (FastAPI) ──► DynamoDB
        │                                                              │ └─► SNS (email cảnh báo / thông báo)
        └─ ảnh biển số ─► S3 ──(sự kiện)──► Lambda OCR ──► DynamoDB (Captures)
                                         CloudWatch: log, đếm cảnh báo bất thường, alarm lỗi
```

| Thành phần theo đề cương | Triển khai |
|---|---|
| Xác thực, phân quyền | **Cognito** User Pool, 3 nhóm `student` / `staff` / `admin`, JWT authorizer ở API Gateway |
| Smart Entry (ảnh → biển số) | Ảnh tải thẳng lên **S3** (presigned POST, tối đa 5MB) → **Lambda OCR** → bảng `Captures`. Nhà cung cấp OCR đổi bằng `OCR_PROVIDER` (`simulated` hoặc `rekognition`) |
| Smart Allocation, Smart Location, SmartPay | Lambda API + **DynamoDB** (trừ phí bằng giao dịch có điều kiện, chống trừ tiền trùng) |
| Thông báo | **SNS**: cảnh báo mức `danger` và thông báo của quản trị gửi qua topic (email) |
| Giám sát | **CloudWatch**: log 14 ngày, metric đếm `SMARTPARK_ALERT`, alarm khi có lỗi Lambda hoặc ≥5 cảnh báo/15 phút |
| Bảo mật dữ liệu | S3 chặn truy cập công khai, mã hoá, **tự xoá ảnh sau 7 ngày**; Captures có TTL 7 ngày |

```
backend/app/main.py        API (FastAPI) + handler Lambda (Mangum)
backend/app/auth.py        xác thực: AUTH_MODE=local | cognito
backend/app/repo.py        DynamoDB (boto3): giao dịch, GSI, điều kiện ghi
backend/app/ocr.py         mô-đun nhận diện biển số (đổi nhà cung cấp được)
backend/app/ocr_worker.py  Lambda kích hoạt bởi S3
backend/app/notify.py      log có cấu trúc + SNS
backend/app/bootstrap.py   tạo bảng local, nạp dữ liệu mô phỏng, tạo tài khoản demo Cognito
template.yaml              toàn bộ hạ tầng AWS (SAM)
frontend/                  React: đăng nhập, sinh viên, nhân viên, quản trị
```

Tài khoản demo: `sv001`…`sv040` / `123456` · `staff` / `staff123` · `admin` / `admin123`.
Mật khẩu 6 ký tự chỉ để demo; chính sách mật khẩu Cognito trong `template.yaml` đang nới lỏng, **siết lại khi chạy thật**.

---

## Phần A – Cài công cụ (một lần)
Python 3.10+, Node 18+, Git, AWS CLI v2, AWS SAM CLI, Docker (cần cho `sam build --use-container`), VS Code + AWS Toolkit.

## Phần B – Chạy hoàn toàn trên máy (không tốn tiền AWS)

Chế độ local dùng token tự ký, DynamoDB giả lập, ảnh gửi thẳng vào API (không qua S3).

```bash
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=ap-southeast-1
export DYNAMODB_ENDPOINT=http://127.0.0.1:8001 TABLE_PREFIX=smartpark-
```
1. Terminal riêng bật DynamoDB giả lập: `moto_server -p 8001` (hoặc `docker compose up`).
2. `python -m app.bootstrap --create --seed` (tạo 7 bảng, nạp 40 SV, 14 ngày lịch sử, ví, cảnh báo).
3. `uvicorn app.main:app --reload --port 8000` và, ở terminal khác, `cd frontend && npm install && npm run dev` → http://localhost:5173
4. Test: `pytest -q` (17 test, dùng moto, không cần bước 1–2). Test bao gồm đường đi qua Lambda handler với claims Cognito, luồng S3 → Lambda OCR, SNS.

Thử OCR mô phỏng: ở tài khoản `staff`, chọn một ảnh bất kỳ có **tên file chứa biển số**, ví dụ `29-B1 123.45.jpg`.

## Phần C – Nối tài khoản AWS
1. Tạo tài khoản AWS, bật MFA cho root, không dùng root hằng ngày.
2. Billing → **Budgets**: đặt ngưỡng (ví dụ 5 USD/tháng) có báo email.
3. `aws configure sso` (khuyến nghị) hoặc `aws configure`, region `ap-southeast-1`. Kiểm tra: `aws sts get-caller-identity`.

## Phần D – Triển khai lên AWS

Mở terminal **mới** (không còn biến `DYNAMODB_ENDPOINT`, `AWS_ACCESS_KEY_ID=test…` của phần B), ở thư mục gốc:

```bash
sam validate --lint
sam build --use-container
sam deploy --guided      # Stack name: smartpark-dev · Region: ap-southeast-1
```
Các tham số khi deploy: `Stage` (dev), `AllowedOrigin` (để `*` khi thử, đặt domain frontend khi chạy thật), `OcrProvider` (`simulated`), `AlertEmail` (email nhận cảnh báo; AWS gửi thư xác nhận, bạn phải bấm xác nhận).
Cuối lệnh, mục **Outputs** in `ApiUrl`, `UserPoolId`, `UserPoolClientId`, `ImagesBucketName`.

**Nạp dữ liệu mô phỏng và tạo tài khoản demo trong Cognito** (một lần):
```bash
cd backend
export AWS_DEFAULT_REGION=ap-southeast-1 TABLE_PREFIX=smartpark-dev- USER_POOL_ID=<UserPoolId>
python -m app.bootstrap --seed --seed-cognito
```

**Kiểm tra:** `<ApiUrl>/docs` không dùng được vì mọi đường dẫn khác `/api/auth/*` cần token. Thử đăng nhập:
```bash
curl -X POST <ApiUrl>/api/auth/login -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}'
```
Dùng `token` trả về: `curl <ApiUrl>/api/admin/stats -H "Authorization: Bearer <token>"`.
Xem log: `sam logs --stack-name smartpark-dev --tail`. Metric/alarm: CloudWatch → namespace `SmartPark`.

**Frontend gọi API trên AWS:**
```bash
cd frontend && echo "VITE_API_URL=<ApiUrl>" > .env.local && npm run dev
```
(Đưa lên mạng: `npm run build` rồi đẩy `dist/` lên S3 + CloudFront; cập nhật `AllowedOrigin` thành domain đó.)

**Bật Rekognition (tuỳ chọn, tính phí theo ảnh):** `sam deploy --parameter-overrides OcrProvider=rekognition`. Bạn cần tự đo độ chính xác trên ảnh biển số thật của nhà xe.

**Cập nhật code:** `sam build --use-container && sam deploy`.
**Dọn dẹp sau khi demo:** xoá ảnh còn trong bucket nếu có, rồi `sam delete --stack-name smartpark-dev`.

## Phần E – GitHub, làm việc nhóm
```bash
git init -b main && git add . && git commit -m "feat: SmartPark Campus"
git remote add origin https://github.com/<tai-khoan>/smartpark-campus.git && git push -u origin main
```
Mỗi người một nhánh `feature/...`, merge qua Pull Request; CI (`ci.yml`) chạy test + build. Triển khai tự động (`deploy.yml`, chạy thủ công) dùng OIDC: tạo IAM Role tin cậy GitHub, thêm secret `AWS_ROLE_ARN`. Không commit khoá AWS, `.env*`, `samconfig.toml` nếu chứa giá trị nhạy cảm.

## Giới hạn cần ghi trung thực trong báo cáo
- **Chưa kiểm chứng trên tài khoản AWS thật:** code được test với moto (giả lập) và template qua `cfn-lint`; lần `sam deploy` đầu tiên có thể phát sinh lỗi cấu hình.
- **OCR mặc định là mô phỏng.** Nhà cung cấp `rekognition` đã có code và test với dữ liệu giả; độ chính xác thực tế (nhất là biển số xe máy 2 dòng, ban đêm, ngược sáng) chưa được đo. Đây là nội dung kiểm thử trong đề cương.
- **GPS và nạp tiền là mô phỏng.** Dữ liệu là ngẫu nhiên, không phải số liệu thực của nhà trường.
- Token Cognito hết hạn sau 8 giờ, giao diện chưa tự làm mới (sẽ yêu cầu đăng nhập lại).
- Một số API quản trị dùng `Scan` vì dữ liệu nhỏ; mở rộng cần đổi sang truy vấn theo index.
- Hiện chưa có CloudFront/WAF, chưa mã hoá KMS riêng, chưa kiểm tra quyền sử dụng hình ảnh theo quy định của nhà trường.
