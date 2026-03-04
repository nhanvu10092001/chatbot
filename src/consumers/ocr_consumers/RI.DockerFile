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

# Copy the source code for the Python package to the container
ADD ./src/consumers/ocr_consumers /ocr_consumers
ADD ./src/utils_packages/mq_packages /mq_packages
RUN pip install -e mq_packages

WORKDIR /ocr_consumers

RUN pip install -r requirements.txt

# Set entrypoint script (already copied via ADD above)
RUN chmod +x /ocr_consumers/entrypoint.sh

ENTRYPOINT ["/ocr_consumers/entrypoint.sh"]
CMD ["python3", "re_inv_ocr_consumer.py"]
