# 

**** là một nền tảng tích hợp đa dịch vụ, được thiết kế để kết nối và tối ưu hóa tất cả các giải pháp trí tuệ nhân tạo hiện có của công ty

## Getting started

1. Install system:
    
    clean you system: While it isn’t mandatory, we highly recommend it

    `docker system prune`
- Run minio + mongodb + kafka

    ```bash
    docker compose -f docker-compose.network.yaml -f docker-compose.redis.yaml -f docker-compose.kafka.yaml -f docker-compose.mongodb.yaml -f docker-compose.minio.yaml -f docker-compose.elastic.yaml -f docker-compose.postgres.yaml -f docker-compose.traefik.yaml up 
    ```

- Run traefik [NOT DONE YET - DO NOT RUN IT]

    ```bash
    docker compose -f docker-compose.traefik.yaml up -d
    ```

    access dashboard: `http://localhost:8080/dashboard/`

2. Install packages:

    **For dev**

    ```bash
    python3 --version # check
    python3 -m venv venv
    source venv/bin/activate
    pip install -e mq_packages/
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
    # Run one of following 
    fastapi run image_app/main.py    # for dev
    docker-compose -f docker-compose.network.yaml -f docker-compose.redis.yaml -f docker-compose.kafka.yaml -f docker-compose.mongodb.yaml -f docker-compose.minio.yaml -f docker-compose.image_api.yaml up image_api  # for deployment
    ```

5. Run consumers

    ```bash
    cd consumers
    pip install -r requirements.txt
    # run blur consumer
    source .env
    python blurring_consumer.py
    #or upload consummer
    source .env
    python upload_consumer.py
    
    # or any supported consumer
    source .env
    python xxxxx_consumer.py
    ```

NOTE: you can control Kafka message queue via `http://localhost:9090/`