#!/bin/bash
# Creates all required Kafka topics for the document processing pipeline.
# Run this once after Kafka starts, or use auto.create.topics.enable=true.

set -e

KAFKA_BROKER="${KAFKA_BROKER:-kafka:29092}"
PARTITIONS="${KAFKA_PARTITIONS:-3}"
REPLICATION="${KAFKA_REPLICATION:-1}"

TOPICS=(
    "document.index"
    "document.delete"
    "document.index.dlq"
    "document.delete.dlq"
)

echo "=== Creating Kafka Topics ==="
echo "Broker: $KAFKA_BROKER"
echo "Partitions: $PARTITIONS"
echo "Replication Factor: $REPLICATION"
echo ""

for TOPIC in "${TOPICS[@]}"; do
    echo -n "Creating topic '$TOPIC'... "
    kafka-topics.sh \
        --bootstrap-server "$KAFKA_BROKER" \
        --create \
        --topic "$TOPIC" \
        --partitions "$PARTITIONS" \
        --replication-factor "$REPLICATION" \
        --if-not-exists \
        2>/dev/null && echo "OK" || echo "ALREADY EXISTS"
done

echo ""
echo "=== Topic List ==="
kafka-topics.sh --bootstrap-server "$KAFKA_BROKER" --list
