FROM nvidia/cuda:11.8.0-cudnn8-devel-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive

# Install Python 3.11 + system deps
RUN apt-get update && \
    apt-get install -y software-properties-common && \
    add-apt-repository ppa:deadsnakes/ppa -y && \
    apt-get update && \
    apt-get install -y \
        python3.11 python3.11-dev curl git \
        build-essential libffi-dev libssl-dev \
        libsm6 libxext6 libgl1 ffmpeg && \
    ln -sf /usr/bin/python3.11 /usr/bin/python && \
    curl -sS https://bootstrap.pypa.io/get-pip.py | python && \
    pip install --upgrade pip setuptools wheel

# Install mq_packages local
COPY ./src/utils_packages/mq_packages /mq_packages
RUN pip install -e /mq_packages

# Copy consumer code
COPY ./src/consumers/hybrid_ocr_consumers /app
WORKDIR /app

# PaddlePaddle 3.x dùng index URL riêng
RUN pip install paddlepaddle-gpu==3.2.0 --extra-index-url https://www.paddlepaddle.org.cn/packages/stable/cu118/

# Cài torch trước vì detectron2 cần torch khi build
RUN pip install torch==2.4.1+cu118 torchvision==0.19.1+cu118 --extra-index-url https://download.pytorch.org/whl/cu118

# detectron2 cần --no-build-isolation để thấy torch đã cài
RUN pip install --no-build-isolation 'detectron2 @ git+https://github.com/facebookresearch/detectron2.git@fd27788985af0f4ca800bca563acdb700bb890e2'

RUN pip install -r requirements_docker.txt
