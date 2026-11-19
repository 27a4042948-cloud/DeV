"""Mô-đun nhận diện biển số, thay được nhà cung cấp bằng biến OCR_PROVIDER:
  simulated   – mô phỏng (đọc biển số từ tên file, hoặc chọn ngẫu nhiên) – mặc định
  rekognition – Amazon Rekognition DetectText (tính phí theo ảnh; độ chính xác phải tự kiểm thử)
Cả hai đều dùng chung luồng: ảnh -> S3 -> Lambda (ocr_worker) -> process_capture -> DynamoDB."""
import os, random, re
import boto3
from . import repo
from .util import now

FILENAME_RE = re.compile(r"(\d{2})[-_ ]?([A-Z]\d)[-_ ]?(\d{3})[._-]?(\d{2})", re.I)
PLATE_RE = re.compile(r"\d{2}[A-Z][A-Z0-9]?\d{4,5}")


def provider_name():
    return os.environ.get("OCR_PROVIDER", "simulated")


def parse_plate(lines):
    """lines: [(văn bản, độ tin cậy 0-100)]. Biển 2 dòng ('29-B1' + '123.45') được ghép lại."""
    if not lines: return None
    joined = "".join(re.sub(r"[^0-9A-Z]", "", t.upper()) for t, _ in lines)
    m = PLATE_RE.search(joined)
    return (m.group(0), round(min(c for _, c in lines) / 100, 2)) if m else None


_rek = None


def _rekognition():
    global _rek
    if _rek is None: _rek = boto3.client("rekognition", region_name=repo.region())
    return _rek


def _simulated(image: bytes, hint: str):
    m = FILENAME_RE.search(hint or "")
    if m: plate, conf = "".join(m.groups()).upper(), round(random.uniform(0.9, 0.99), 2)
    else: plate, conf = random.choice([v["plate"] for v in repo.all_vehicles()]), round(random.uniform(0.88, 0.99), 2)
    if random.random() < 0.08 and plate[-1].isdigit():  # giả lập đọc sai 1 ký tự
        plate, conf = plate[:-1] + str((int(plate[-1]) + 1) % 10), round(random.uniform(0.55, 0.75), 2)
    return plate, conf


def _rekognition_read(image: bytes, hint: str):
    r = _rekognition().detect_text(Image={"Bytes": image})
    lines = [(d["DetectedText"], d["Confidence"]) for d in r["TextDetections"] if d["Type"] == "LINE"]
    return parse_plate(lines) or (None, 0)


def recognize(image: bytes, hint: str = ""):
    plate, conf = (_rekognition_read if provider_name() == "rekognition" else _simulated)(image, hint)
    return {"plate": plate, "confidence": conf, "provider": provider_name()}


def process_capture(capture_id: str, image: bytes):
    """Chạy OCR cho 1 bản ghi Captures và ghi kết quả vào DynamoDB."""
    cap = repo.get_capture(capture_id)
    if not cap: return None
    try:
        r = recognize(image, cap.get("hint", ""))
    except Exception as e:
        repo.update_capture(capture_id, status="error", error=str(e)[:200], finished_at=now().isoformat())
        raise
    repo.update_capture(capture_id, status="done" if r["plate"] else "no_plate", plate=r["plate"], confidence=r["confidence"],
                        provider=r["provider"], registered=bool(r["plate"] and repo.get_vehicle(r["plate"])), finished_at=now().isoformat())
    return repo.get_capture(capture_id)
