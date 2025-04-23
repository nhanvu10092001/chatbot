import boto3
from botocore.client import Config
from const import (
    FS_ACCESS_KEY,
    FS_ENDPOINT,
    FS_SECRET_KEY,
    FS_BUCKET,
)

s3_client = boto3.client(
    "s3",
    endpoint_url=f"http://{FS_ENDPOINT}",  # Change to https if using SSL
    aws_access_key_id=FS_ACCESS_KEY,
    aws_secret_access_key=FS_SECRET_KEY,
    config=Config(signature_version="s3v4"),
    # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
)
