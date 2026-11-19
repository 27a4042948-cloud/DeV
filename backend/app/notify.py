"""Ghi log có cấu trúc (CloudWatch) và gửi thông báo qua SNS (nếu có NOTIFY_TOPIC_ARN)."""
import json, logging, os
import boto3
from . import repo

log = logging.getLogger("smartpark")
log.setLevel(logging.INFO)


def event(name: str, **kw):
    """Dòng log dạng SMARTPARK_<TÊN> {json}; CloudWatch Metric Filter đếm các dòng SMARTPARK_ALERT."""
    log.info("SMARTPARK_%s %s", name.upper(), json.dumps(kw, ensure_ascii=False, default=str))


def publish(subject: str, message: str) -> bool:
    topic = os.environ.get("NOTIFY_TOPIC_ARN")
    if not topic:
        return False
    try:
        boto3.client("sns", region_name=repo.region()).publish(TopicArn=topic, Subject=subject[:99], Message=message)
        return True
    except Exception:  # không để lỗi thông báo làm hỏng nghiệp vụ chính
        log.exception("SNS publish failed")
        return False
