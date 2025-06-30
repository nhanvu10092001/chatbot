import os

import boto3
from botocore.client import Config

s3_client = boto3.client(
    "s3",
    endpoint_url=f"http://{os.getenv('FS_ENDPOINT')}",  # Change to https if using SSL
    aws_access_key_id=os.getenv('FS_ACCESS_KEY'),
    aws_secret_access_key=os.getenv('FS_SECRET_KEY'),
    config=Config(signature_version="s3v4"),
    # region_name=os.getenv("MINIO_REGION", "us-east-1")  # Set a default region
)
