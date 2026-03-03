
# Stage 1: Builder (có Python 3.11)
FROM python:3.11.10 AS builder

ENV DEBIAN_FRONTEND=noninteractive

# Cài các tool build và Python packages
RUN apt-get update && apt-get install -y \
    build-essential \
    libffi-dev \
    libssl-dev

# Copy source vào container
# WORKDIR /build
ADD ./src/utils_packages/mq_packages /mq_packages
COPY ./src/consumers/image_blur_consumers ./image_blur_consumers

# Cài pip & build package
RUN pip install --upgrade pip setuptools wheel 
# pip install -e mq_packages && \
# pip install -r image_blur_consumers/requirements.txt

# Stage 2: Runtime (có CUDA + cài sẵn Python 3.11 từ stage builder)
FROM nvidia/cuda:12.1.1-cudnn8-devel-ubuntu20.04

ENV DEBIAN_FRONTEND=noninteractive

# Cài Python 3.11 theo kiểu thủ công (từ deadsnakes)
RUN apt-get update && \
    apt-get install -y software-properties-common && \
    add-apt-repository ppa:deadsnakes/ppa -y && \
    apt-get update && \
    apt-get install -y python3.11 python3.11-distutils curl && \
    ln -sf /usr/bin/python3.11 /usr/bin/python && \
    curl -sS https://bootstrap.pypa.io/get-pip.py | python



# Copy dependencies từ builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /image_blur_consumers /app
COPY --from=builder /mq_packages /mq_packages

RUN pip install  -e /mq_packages
WORKDIR /app
RUN pip install  -r requirements.txt
CMD ["python", "consumer.py"]
