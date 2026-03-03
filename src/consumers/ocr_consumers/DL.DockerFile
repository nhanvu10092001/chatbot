FROM  python:3.11.10 AS builder
ENV DEBIAN_FRONTEND=noninteractive
# Install necessary build tools and dependencies for building the package
RUN apt-get update && apt-get install ffmpeg libsm6 libxext6 -y \
    python3 python3-pip python3-dev \
    build-essential \
    libffi-dev \
    libssl-dev \
    && pip3 install --upgrade pip setuptools wheel
# Copy the source code for the Python package to the container
# ADD ./mq_packages /mq_packages
ADD ./src/consumers/ocr_consumers /ocr_consumers
ADD ./src/utils_packages/mq_packages /mq_packages
RUN pip install -e mq_packages

WORKDIR /ocr_consumers

RUN pip install -r requirements.txt

CMD ["python3", "driver_license_consumer.py"]

