#!/bin/sh
set -e

echo "[entrypoint] Setting up MinIO alias..."
mc alias set minio "$FS_ENDPOINT" "$FS_ACCESS_KEY" "$FS_SECRET_KEY"

echo "[entrypoint] Downloading model files from MinIO..."
mkdir -p /ocr_consumers/data
mc cp "minio/$FS_BUCKET/data/mapping.xlsx" /ocr_consumers/data/
mc cp "minio/$FS_BUCKET/data/classifer_invoice_receipt.pt" /ocr_consumers/data/

echo "[entrypoint] Starting consumer..."
exec "$@"
