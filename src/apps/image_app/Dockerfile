# Stage 1: Builder stage
FROM  python:3.11.10 AS builder
ENV DEBIAN_FRONTEND=noninteractive
# Install necessary build tools and dependencies for building the package
RUN apt-get update && apt-get install -y \
    python3 python3-pip python3-dev \
    build-essential \
    libffi-dev \
    libssl-dev \
    && pip3 install --upgrade pip setuptools wheel
# Copy the source code for the Python package to the container
ADD ./src/utils_packages/mq_packages /mq_packages
ADD ./src/apps/image_app /image_app
# WORKDIR /mq_packages
# Install the package dependencies and build the package
RUN pip install -e mq_packages
# RUN pip install -e mq_packages/
WORKDIR /image_app

RUN pip install -r requirements.txt

CMD ["python3", "main.py"]