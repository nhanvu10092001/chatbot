FROM  python:3.11.10 AS builder
ENV DEBIAN_FRONTEND=noninteractive
# Install necessary build tools and dependencies for building the package
RUN apt-get update && apt-get install -y \
    ffmpeg libsm6 libxext6 \
    build-essential libffi-dev libssl-dev curl && \
    pip install --upgrade pip setuptools wheel && \
    curl -O https://dl.min.io/client/mc/release/linux-amd64/mc && \
    chmod +x mc && \
    mv mc /usr/local/bin/

# Declare args
ARG FS_ENDPOINT
ARG FS_ACCESS_KEY
ARG FS_SECRET_KEY
ARG FS_BUCKET

# Convert to environment variables for correct substitution
ENV FS_ENDPOINT=${FS_ENDPOINT} \
    FS_ACCESS_KEY=${FS_ACCESS_KEY} \
    FS_SECRET_KEY=${FS_SECRET_KEY} \
    FS_BUCKET=${FS_BUCKET}

# Install mc and copy from MinIO
RUN sh -c "\
    mc alias set minio $FS_ENDPOINT $FS_ACCESS_KEY $FS_SECRET_KEY && \
    mkdir -p /ocr_consumers/data && \
    mc cp minio/$FS_BUCKET/data/mapping.xlsx /ocr_consumers/data/ && \
    mc cp minio/$FS_BUCKET/data/classifer_invoice_receipt.pt /ocr_consumers/data/ \
"

# Copy the source code for the Python package to the container
# ADD ./mq_packages /mq_packages
ADD ./src/consumers/ocr_consumers /ocr_consumers
ADD ./src/utils_packages/mq_packages /mq_packages
RUN pip install -e mq_packages

WORKDIR /ocr_consumers

RUN pip install -r requirements.txt

CMD ["python3", "re_inv_ocr_consumer.py"]

