FROM nvidia/cuda:11.8.0-cudnn8-devel-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive

# Install Python 3.11 + system deps
RUN apt-get update && \
    apt-get install -y software-properties-common && \
    add-apt-repository ppa:deadsnakes/ppa -y && \
    apt-get update && \
    apt-get install -y \
        python3.11 python3.11-dev curl wget git \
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

# Install MinIO client
RUN wget -q https://dl.min.io/client/mc/release/linux-amd64/mc -O /usr/bin/mc && chmod +x /usr/bin/mc

RUN mkdir -p /app/weights

ENTRYPOINT ["/bin/sh", "-c", "\
    set -e; \
    echo '📡 Setting up MinIO alias...'; \
    mc alias set minio \"$FS_ENDPOINT\" \"$FS_ACCESS_KEY\" \"$FS_SECRET_KEY\" --quiet; \
    if [ ! -f /app/weights/layoutxlm_multi_method/model.safetensors ]; then \
    echo '⬇️ Downloading layoutxlm weights from MinIO...'; \
    mc cp --recursive minio/$FS_BUCKET/weights/layoutxlm_multi_method /app/weights/layoutxlm_multi_method; \
    else \
    echo '✅ layoutxlm weights already exist.'; \
    fi; \
    if [ ! -f /app/weights/lilt_multi_method/model.safetensors ]; then \
    echo '⬇️ Downloading lilt weights from MinIO...'; \
    mc cp --recursive minio/$FS_BUCKET/weights/lilt_multi_method /app/weights/lilt_multi_method; \
    else \
    echo '✅ lilt weights already exist.'; \
    fi; \
    echo '🚀 Starting consumer...'; \
    exec \"$@\"", "--"]

CMD ["python", "consumers.py"]
