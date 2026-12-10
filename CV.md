# SmartPark Campus: chia việc 2 đoạn chat (10/12/2026)

## Quy tắc chung (cả 2 chat đọc trước)
- Code phải đi kèm giải thích để người dùng hiểu sâu.
- Đọc thêm `claude/quyet-dinh-thiet-ke-v2.md` (ví không cho nợ, bỏ ô đỗ, thẻ từ + biển số).
- Bản đánh giá `claude/danh-gia-code-smartpark.md` viết trước v2/v3: phải chạy lại trên code mới nhất rồi mới sửa.
- API là điểm nối. Chat backend đổi đường dẫn, tên trường hoặc mã lỗi thì ghi vào mục "Thay đổi API" bên dưới. Chat frontend đọc mục này trước khi sửa.

## Chat BACKEND (làm trước)
File: main.py, repo.py, config, template.yaml, requirements.txt
- Lỗi 1: trùng phiên khi 2 yêu cầu vào cùng lúc
- Lỗi 4: nạp tiền gửi 2 lần cộng 2 lần (cần mã yêu cầu, phối hợp frontend)
- Lỗi 7: chặn tọa độ sai, cho lưu khu thủ công không cần tọa độ
- Lỗi 9: cảnh báo khi xe ra không có phiên; không mất cảnh báo trùng thời điểm
- Lỗi 10, 11, 12: khóa bí mật, reset-demo, kiểm tra dữ liệu đăng ký
- Lỗi 13: OCR mô phỏng, thông báo mẫu lệch config
- AWS: bảng Locks trong template.yaml, biến SMARTPARK_SECRET

## Chat FRONTEND
File: Student.jsx, Staff.jsx, Admin.jsx, package.json, vite.config.js, index.html
- Lỗi 5: ô mã SV giữ giá trị xe trước
- Lỗi 6: từ chối GPS vẫn lưu tọa độ ngẫu nhiên
- Lỗi 8: sinh viên 2 xe trong bãi chỉ hiện 1
- Lỗi 4 (phía giao diện): gửi mã yêu cầu, khóa nút khi đang xử lý
- Giữ giao diện v3: xanh #0B5FFF, nền #F6F5F1, Be Vietnam Pro

## Đã hết hiệu lực do v2
Lỗi 2 (trùng chỗ A-2) và lỗi 3 (chặn khi số dư âm).

## Chưa làm (cần cả 2 phía, backend trước)
Quên mật khẩu, duyệt biển số, báo trừ sai/hoàn tiền, quy tắc tính phí, báo cáo xuất file, nhật ký thao tác, phân quyền, xử lý thủ công xe lạ. "Cho ra ghi nợ" cần chốt lại vì trái với quyết định không cho nợ.

## Thay đổi API (backend v3, 10/12/2026)
Đã đối chiếu từng API mà frontend v3 gọi bằng `backend/test_contract.py` (moto, đủ 3 vai trò): 0 lỗi. `test_api.py`: 0 lỗi.

### Trạng thái các mục backend
| Mục | Trạng thái | Ghi chú |
|---|---|---|
| Lỗi 1 trùng phiên | Xong | Khóa `PLATE#<biển>` trong bảng Locks + giao dịch DynamoDB |
| Lỗi 4 nạp tiền 2 lần | Xong | `POST /me/topup` bắt buộc `request_id` (8-40 ký tự chữ, số, `-`); Transactions id `T-topup-<request_id>` |
| Lỗi 7 tọa độ | Xong | Chọn khu thủ công không cần tọa độ; lat/lng sai bị từ chối; mã lỗi GPS_WEAK, OUT_OF_RANGE, NO_LOCATION, BAD_ZONE, SESSION_CHANGED, ZONE_FULL |
| Lỗi 9 cảnh báo | Xong | Xe ra không có phiên tạo cảnh báo; id cảnh báo có hậu tố ngẫu nhiên |
| Lỗi 10 khóa bí mật | Xong | Lambda báo lỗi nếu thiếu `SMARTPARK_SECRET`; chạy local dùng khóa ngẫu nhiên |
| Lỗi 11 reset-demo | Xong | `ALLOW_RESET` mặc định "0", gọi sẽ trả 403 |
| Lỗi 12 dữ liệu đăng ký | Xong | Kiểm tra biển số, tên, mã SV; không tạo tài khoản mồ côi |
| Lỗi 13 OCR, thông báo mẫu | Xong | OCR mô phỏng chỉ đọc biển từ tên file, không có thì trả không nhận ra; thông báo mẫu đã sửa |
| AWS template.yaml | Cần làm tay | Chưa có file template của nhóm, xem đoạn cấu hình bên dưới |

### Thay đổi so với bản trước
- `GET /api/admin/users`: nay luôn có trường `card_id` (null nếu chưa cấp thẻ).
- `GET /api/zones` trả `{zones, recommended, fee}`.
- `GET /api/admin/stats` có thêm `fee`, `total_balance`, `paid_today`, `failed_today`.
- Mới: `GET /api/gate/lookup?plate=&card_id=` (chỉ đọc, không tạo cảnh báo): `{plate, display, registered, fee, card: none|match|mismatch|unknown, owner, session}`.
- Mới: `GET /api/admin/sessions` và `GET /api/admin/transactions` (tối đa 200 dòng).
- Mới: `GET /api/gate/alerts`, `POST /api/admin/users/{username}/card`.
- `POST /gate/entry` và `/gate/exit` bắt buộc `card_id` cùng `plate`.
- `GET /api/me` trả `active_sessions`; `GET /api/me/car` trả `{sessions: [...]}` (nhiều xe).
- Biển hiển thị dạng `29B1-123.45`, tiền dạng `124.000 đ`.

### Cần thêm vào template.yaml (SAM)
Backend đặt tên bảng bằng `TABLE_PREFIX` + tên bảng (mặc định `smartpark-`), nên bảng mới phải tên `smartpark-Locks` (cùng tiền tố với các bảng cũ). Không có biến môi trường riêng cho bảng Locks.
```yaml
Parameters:
  SmartparkSecret:
    Type: String
    NoEcho: true          # không in giá trị ra log/console
Resources:
  LocksTable:
    Type: AWS::DynamoDB::Table
    Properties:
      TableName: smartpark-Locks      # phải khớp TABLE_PREFIX + "Locks"
      BillingMode: PAY_PER_REQUEST
      AttributeDefinitions: [{AttributeName: id, AttributeType: S}]
      KeySchema: [{AttributeName: id, KeyType: HASH}]
  # Trong Policies của hàm Lambda: thêm
  #   - DynamoDBCrudPolicy: {TableName: !Ref LocksTable}
  # Trong Environment.Variables của hàm Lambda: thêm
  #   SMARTPARK_SECRET: !Ref SmartparkSecret
```
Không ghi giá trị bí mật vào file; truyền khi deploy: `sam deploy --parameter-overrides SmartparkSecret=<chuỗi ngẫu nhiên dài>`. Nếu nhóm dùng tiền tố bảng khác thì đổi `TableName` cho khớp.

### Chưa kiểm thử
AWS thật, Cognito, S3/Rekognition, đầu đọc thẻ thật, luồng upload ảnh qua giao diện (đã kiểm bằng API với OCR mô phỏng).