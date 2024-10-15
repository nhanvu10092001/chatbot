# 

**** là một nền tảng tích hợp đa dịch vụ, được thiết kế để kết nối và tối ưu hóa tất cả các giải pháp trí tuệ nhân tạo hiện có của công ty

## Getting started

- Run minio

    ```bash
    docker compose -f docker-compose.minio.yaml up -d --remove-orphans
    ```

- Run traefik

    ```bash
    docker compose -f docker-compose.traefik.yaml up -d --remove-orphans
    ```

    access dashboard: `http://localhost:8080/dashboard/`
