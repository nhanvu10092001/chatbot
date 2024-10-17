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

    4.1. Access <http://localhost:9001> with the credentials:
     - Username: minioadmin
     - Password: minioadmin
    4.2. Create your own account.

    4.3. Get your Access Key and Secret Key.

    4.4. Write a config file:

     - For image_app, update `image_app/.env` (refer to [image_app/example.env](image_app/example.env)).
     - For consumers, do the same in `consumers/.env`.


    Run API

    ```bash
    fastapi run image_app/main.py    
    ```

5. Run consumers

    ```bash
    cd consumer
    source .env
    python blurring_consumer.py 
    python upload_consumer.py
    ```
