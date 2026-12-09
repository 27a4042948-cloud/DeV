import os
#phí gửi xe
FEE = int(os.environ.get("PARK_FEE", 3000))
#Khu vực gửi xe
ZONES = [
    {"id": "A", "name": "Khu D2", "capacity": 40, "lat": 21.00745, "lng": 105.82480},
    {"id": "B", "name": "Khu E2", "capacity": 30, "lat": 21.00690, "lng": 105.82540},
    {"id": "C", "name": "Khu Sân bóng", "capacity": 20, "lat": 21.00790, "lng": 105.82420},
]