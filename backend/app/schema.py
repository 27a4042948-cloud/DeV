"""Định nghĩa bảng DynamoDB (dùng cho môi trường local; trên AWS do template.yaml tạo).
Mỗi bảng: khoá chính + các GSI (tên_index, partition_key, sort_key|None)."""
TABLES = {
    "Users": {"key": "username", "gsis": []},
    "Vehicles": {"key": "plate", "gsis": [("by_owner", "owner", None)]},
    "Sessions": {"key": "id", "gsis": [("by_status", "status", "entry_time"), ("by_user", "username", "entry_time")]},
    "Transactions": {"key": "id", "gsis": [("by_user", "username", "ts")]},
    "Alerts": {"key": "id", "gsis": []},
    "Notifications": {"key": "id", "gsis": []},
    "Locks": {"key": "id", "gsis": []},     # khoá PLATE#, CARD# và bộ đếm ZONE#
    "Captures": {"key": "id", "gsis": []},  # kết quả nhận diện biển số từ ảnh (S3 -> Lambda OCR)
}