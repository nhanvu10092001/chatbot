# 

**** là một nền tảng tích hợp đa dịch vụ, được thiết kế để kết nối và tối ưu hóa tất cả các giải pháp trí tuệ nhân tạo hiện có của công ty

## Getting started
1. Install system:

- Run minio + mongodb + kafka

    ```bash
    docker-compose -f docker-compose.kafka.yaml -f docker-compose.mongodb.yaml -f docker-compose.minio.yaml up --remove-orphans
    ```

- Run traefik [NOT DONE YET - DO NOT RUN IT]

    ```bash
    docker compose -f docker-compose.traefik.yaml up -d --remove-orphans
    ```

    access dashboard: `http://localhost:8080/dashboard/`

2. Install packages:

    **For dev**
    
    ```bash
    pip install -e .
    ```
    **For production**: TBD

3. Create Queue

    ```bash
    chmod +x scripts/create_topics.sh
    scripts/create_topics.sh
    ```
4. Run image processing API

    ```bash
    fastapi run app/main.py    
    ```


