#!/bin/bash
set -e

echo "=== Worker Container Initializing ==="

# Wait for Kafka
if [ -n "$MQ_BROKER_URL" ]; then
    KAFKA_HOST=$(echo "$MQ_BROKER_URL" | cut -d: -f1)
    KAFKA_PORT=$(echo "$MQ_BROKER_URL" | cut -d: -f2)
    echo "Waiting for Kafka ($KAFKA_HOST:$KAFKA_PORT)..."
    until nc -z -v -w5 "$KAFKA_HOST" "$KAFKA_PORT" 2>/dev/null; do
        echo "Kafka unavailable - sleeping 3s"
        sleep 3
    done
    echo "Kafka is up!"
fi

# Wait for PostgreSQL
if [ -n "$PG_HOST" ]; then
    echo "Waiting for PostgreSQL ($PG_HOST:${PG_PORT:-5432})..."
    until nc -z -v -w5 "$PG_HOST" "${PG_PORT:-5432}" 2>/dev/null; do
        echo "PostgreSQL unavailable - sleeping 2s"
        sleep 2
    done
    echo "PostgreSQL is up!"
fi

# Wait for MinIO
if [ -n "$MINIO_ENDPOINT" ]; then
    MINIO_HOST=$(echo "$MINIO_ENDPOINT" | cut -d: -f1)
    MINIO_PORT=$(echo "$MINIO_ENDPOINT" | cut -d: -f2)
    echo "Waiting for MinIO ($MINIO_HOST:$MINIO_PORT)..."
    until nc -z -v -w5 "$MINIO_HOST" "$MINIO_PORT" 2>/dev/null; do
        echo "MinIO unavailable - sleeping 2s"
        sleep 2
    done
    echo "MinIO is up!"
fi

echo "Starting worker: $@"
exec "$@"
