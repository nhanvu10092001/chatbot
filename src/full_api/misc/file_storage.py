import boto3
from botocore.client import Config
from const import FS_ACCESS_KEY, FS_ENDPOINT, FS_SECRET_KEY

s3_client = boto3.client(
    "s3",
    endpoint_url=FS_ENDPOINT,
    aws_access_key_id=FS_ACCESS_KEY,
    aws_secret_access_key=FS_SECRET_KEY,
    config=Config(signature_version="s3v4"),
)
