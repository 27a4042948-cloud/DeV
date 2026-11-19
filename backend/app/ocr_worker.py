"""Lambda kích hoạt bởi S3 (ObjectCreated trên tiền tố gate/): đọc ảnh -> OCR -> ghi DynamoDB."""
from urllib.parse import unquote_plus
import boto3
from .ocr import process_capture


def handler(event, context=None):
    s3 = boto3.client("s3")
    for rec in event.get("Records", []):
        bucket, key = rec["s3"]["bucket"]["name"], unquote_plus(rec["s3"]["object"]["key"])
        capture_id = key.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        process_capture(capture_id, s3.get_object(Bucket=bucket, Key=key)["Body"].read())
