import io, os, types
import boto3, pytest
from fastapi.testclient import TestClient
from app import notify, ocr, ocr_worker, repo
from app.main import app

c = TestClient(app)


def staff():
    r = c.post("/api/auth/login", json={"username": "staff", "password": "staff123"})
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_parse_plate():
    assert ocr.parse_plate([("29-B1", 98.7), ("123.45", 97.2)]) == ("29B112345", 0.97)   # biển 2 dòng
    assert ocr.parse_plate([("HONDA", 99), ("29-B1 123.45", 90)])[0] == "29B112345"
    assert ocr.parse_plate([("khong co bien so", 90)]) is None and ocr.parse_plate([]) is None


def test_rekognition_provider(monkeypatch):
    fake = types.SimpleNamespace(detect_text=lambda Image: {"TextDetections": [
        {"DetectedText": "29-B1", "Type": "LINE", "Confidence": 98.7}, {"DetectedText": "123.45", "Type": "LINE", "Confidence": 97.2},
        {"DetectedText": "29-B1", "Type": "WORD", "Confidence": 99.0}]})
    monkeypatch.setattr(ocr, "_rekognition", lambda: fake)
    monkeypatch.setenv("OCR_PROVIDER", "rekognition")
    assert ocr.recognize(b"img") == {"plate": "29B112345", "confidence": 0.97, "provider": "rekognition"}


def test_capture_flow_local_mode():
    h = staff()
    r = c.post("/api/gate/captures", json={"filename": "29-B1 123.45.jpg"}, headers=h).json()
    assert r["upload"]["mode"] == "api"
    assert c.get(f"/api/gate/captures/{r['id']}", headers=h).json()["status"] == "pending"
    assert c.put(r["upload"]["url"], content=b"\xff\xd8fake-jpeg", headers=h).status_code == 200
    cap = c.get(f"/api/gate/captures/{r['id']}", headers=h).json()
    assert cap["status"] == "done" and cap["plate"] in ("29B112345", "29B112346") and cap["provider"] == "simulated"
    assert c.put(r["upload"]["url"], content=b"", headers=h).status_code == 413
    assert c.post("/api/gate/captures", json={}).status_code == 401


def test_capture_flow_s3_to_lambda():
    """Ảnh -> S3 -> (sự kiện S3) -> Lambda OCR -> DynamoDB. Sự kiện S3 được dựng tay như thật."""
    s3 = boto3.client("s3", region_name="ap-southeast-1")
    s3.create_bucket(Bucket="smartpark-test-images", CreateBucketConfiguration={"LocationConstraint": "ap-southeast-1"})
    os.environ["IMAGE_BUCKET"] = "smartpark-test-images"
    try:
        h = staff()
        r = c.post("/api/gate/captures", json={"filename": "29-C3 456.78.jpg", "content_type": "image/jpeg"}, headers=h).json()
        up = r["upload"]
        assert up["mode"] == "s3" and "key" in up["fields"] and up["fields"]["key"] == f"gate/{r['id']}.jpg"
        assert c.put(f"/api/gate/captures/{r['id']}/image", content=b"x", headers=h).status_code == 400  # phải đi đường S3
        s3.put_object(Bucket="smartpark-test-images", Key=up["fields"]["key"], Body=b"\xff\xd8img")        # trình duyệt tải ảnh lên
        ocr_worker.handler({"Records": [{"s3": {"bucket": {"name": "smartpark-test-images"}, "object": {"key": up["fields"]["key"]}}}]})
        cap = c.get(f"/api/gate/captures/{r['id']}", headers=h).json()
        assert cap["status"] == "done" and cap["plate"].startswith("29C3456")
        assert cap["registered"] is False
    finally:
        os.environ.pop("IMAGE_BUCKET")


def test_sns_published_for_danger_alert_and_announcement(monkeypatch):
    sent = []
    monkeypatch.setattr(notify, "publish", lambda subject, message: sent.append((subject, message)) or True)
    h = staff()
    busy = {s["plate"] for s in repo.active_sessions()}
    v = next(v for v in repo.all_vehicles() if v["plate"] not in busy and repo.get_user(v["owner"])["balance"] >= 3000)
    c.post("/api/gate/entry", json={"plate": v["plate"]}, headers=h)
    c.post("/api/gate/exit", json={"plate": v["plate"], "card_id": "nguoi_la"}, headers=h)   # PLATE_MISMATCH = danger
    assert any("PLATE_MISMATCH" in s for s, _ in sent)
    adm = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["token"]}
    c.post("/api/admin/announce", json={"title": "Bảo trì", "message": "Khu B đóng cửa"}, headers=adm)
    assert any("Bảo trì" in s for s, _ in sent)


def test_sns_publish_real_call_does_not_raise():
    """Gọi SNS thật (moto) và khi topic không tồn tại: không được làm hỏng nghiệp vụ."""
    arn = boto3.client("sns", region_name="ap-southeast-1").create_topic(Name="smartpark-test")["TopicArn"]
    os.environ["NOTIFY_TOPIC_ARN"] = arn
    try:
        assert notify.publish("tiêu đề", "nội dung") is True
        os.environ["NOTIFY_TOPIC_ARN"] = arn + "-khong-ton-tai"
        assert notify.publish("tiêu đề", "nội dung") is False
    finally:
        os.environ.pop("NOTIFY_TOPIC_ARN")
