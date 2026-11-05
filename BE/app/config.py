"""Unified configuration manager loading from .env and graph_rag_config.yaml."""

import copy
import logging
import os
import yaml
from pathlib import Path
from typing import Any, Dict
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

for _env_candidate in (
    Path(__file__).parent.parent / ".env",
    Path(__file__).parent.parent.parent / ".env",
):
    if _env_candidate.exists():
        load_dotenv(_env_candidate)
        break

CONFIG_PATH = Path(__file__).parent.parent / "graph_rag_config.yaml"


def _parse_bool(val) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    return bool(val)


def normalize_host_url(url: str | None) -> str | None:
    """Normalize host URL or host:port for container runtime."""
    if not url:
        return url
    return url.strip()


class Settings:
    """Unified settings from .env + YAML configuration.

    Resolution order: env var > YAML value > hardcoded default.
    """

    def __init__(self, config_dict: Dict[str, Any]):
        self.raw = config_dict

        # LLM Config
        llm_dict = config_dict.get("llm", {})
        self.llm_provider = os.getenv("LLM_PROVIDER") or llm_dict.get("provider") or "openai"

        if self.llm_provider == "claude":
            claude_dict = llm_dict.get("claude", {})
            self.llm_model = os.getenv("LLM_MODEL") or claude_dict.get("model") or "claude-haiku-4-5-20251001"
            self.llm_temperature = float(os.getenv("LLM_TEMPERATURE") or claude_dict.get("temperature") or 0.7)
            self.llm_max_tokens = int(claude_dict.get("max_tokens") or 4096)
            self.anthropic_api_key = (
                os.getenv("ANTHROPIC_API_KEY")
                or os.getenv("ANTHROPIC_AUTH_TOKEN")
                or claude_dict.get("api_key")
                or ""
            )
            self.anthropic_api_url = normalize_host_url(
                os.getenv("LLM_ANTHROPIC_API_URL")
                or os.getenv("ANTHROPIC_BASE_URL")
                or claude_dict.get("base_url")
                or "http://host.docker.internal:8080"
            )
            self.openai_api_key = os.getenv("OPENAI_API_KEY") or ""
            self.openai_api_base = None
        else:
            openai_dict = llm_dict.get("openai", {})
            self.llm_model = os.getenv("LLM_MODEL") or openai_dict.get("model") or "gpt-4o-mini"
            self.llm_temperature = float(os.getenv("LLM_TEMPERATURE") or openai_dict.get("temperature") or 0.7)
            self.llm_max_tokens = 4096
            self.openai_api_key = os.getenv("OPENAI_API_KEY") or openai_dict.get("api_key") or ""
            self.openai_api_base = normalize_host_url(
                os.getenv("LLM_OPENAI_API_BASE")
                or os.getenv("OPENAI_API_BASE")
                or os.getenv("OPENAI_BASE_URL")
                or openai_dict.get("base_url")
                or "http://host.docker.internal:8080/v1"
            )
            self.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN") or ""
            self.anthropic_api_url = None

        # Embeddings Config
        emb_dict = config_dict.get("embeddings", {})
        self.embeddings_provider = os.getenv("EMBEDDINGS_PROVIDER") or emb_dict.get("provider") or "openai"
        self.embeddings_model = (
            os.getenv("EMBEDDINGS_MODEL")
            or emb_dict.get("openai", {}).get("model")
            or "text-embedding-3-small"
        )
        self._emb_openai_base = normalize_host_url(
            os.getenv("EMBEDDINGS_OPENAI_API_BASE")
            or os.getenv("OPENAI_API_BASE")
            or os.getenv("OPENAI_BASE_URL")
            or emb_dict.get("openai", {}).get("base_url")
            or self.openai_api_base
            or "http://host.docker.internal:8082/v1"
        )

        # Server Config
        server_dict = config_dict.get("server", {})
        self.server_host = os.getenv("SERVER_HOST") or server_dict.get("host") or "0.0.0.0"
        self.server_port = int(os.getenv("SERVER_PORT") or server_dict.get("port") or 8000)

        cors_env = os.getenv("CORS_ORIGINS")
        if cors_env:
            self.cors_origins = [origin.strip() for origin in cors_env.split(",") if origin.strip()]
        elif "cors_origins" in server_dict:
            raw_origins = server_dict["cors_origins"]
            if isinstance(raw_origins, list):
                self.cors_origins = [str(o).strip() for o in raw_origins if str(o).strip()]
            elif isinstance(raw_origins, str):
                self.cors_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
            else:
                self.cors_origins = ["http://frontend:3000"]
        else:
            self.cors_origins = ["http://frontend:3000"]

        # Postgres Config
        pg_dict = config_dict.get("postgres", {})
        self.pg_host = (os.getenv("PG_HOST") or pg_dict.get("host") or "postgres").strip()
        self.pg_port = int(os.getenv("PG_PORT") or pg_dict.get("port") or 5432)
        self.pg_user = os.getenv("PG_USER") or pg_dict.get("user") or "postgres"
        self.pg_password = os.getenv("PG_PASSWORD") or pg_dict.get("password") or "postgres"
        self.pg_database = os.getenv("PG_DATABASE") or pg_dict.get("database") or "graph_rag_db"

        # MinIO Config
        minio_dict = config_dict.get("minio", {})
        self.minio_endpoint = normalize_host_url(
            os.getenv("MINIO_ENDPOINT") or minio_dict.get("endpoint") or "minio:9000"
        ) or "minio:9000"
        self.minio_access_key = os.getenv("MINIO_ACCESS_KEY") or minio_dict.get("access_key") or "minioadmin"
        self.minio_secret_key = os.getenv("MINIO_SECRET_KEY") or minio_dict.get("secret_key") or "minioadmin"
        self.minio_secure = _parse_bool(os.getenv("MINIO_SECURE") or minio_dict.get("secure") or False)
        self.minio_bucket = os.getenv("MINIO_BUCKET") or minio_dict.get("bucket") or "documents"

        # Message Queue Configuration
        mq_dict = config_dict.get("message_queue", {})
        self.mq_type = os.getenv("MQ_TYPE") or mq_dict.get("type") or "kafka"
        self.mq_broker_url = normalize_host_url(
            os.getenv("MQ_BROKER_URL")
            or mq_dict.get("broker_url")
            or "kafka:29092"
        ) or "kafka:29092"
        self.mq_index_topic = (
            os.getenv("MQ_INDEX_TOPIC")
            or mq_dict.get("index_topic")
            or "document.index"
        )
        self.mq_delete_topic = (
            os.getenv("MQ_DELETE_TOPIC")
            or mq_dict.get("delete_topic")
            or "document.delete"
        )
        self.mq_consumer_group = (
            os.getenv("MQ_CONSUMER_GROUP")
            or mq_dict.get("consumer_group")
            or "rag-workers"
        )
        self.mq_max_retries = int(
            os.getenv("MQ_MAX_RETRIES") or mq_dict.get("max_retries") or 3
        )

        # Webhook Configuration
        webhook_dict = config_dict.get("webhook", {})
        self.webhook_base_url = normalize_host_url(
            os.getenv("WEBHOOK_BASE_URL")
            or webhook_dict.get("base_url")
            or "http://backend:8000"
        ) or "http://backend:8000"
        self.webhook_secret = (
            os.getenv("WEBHOOK_SECRET")
            or webhook_dict.get("secret")
            or ""
        )
        self.webhook_timeout = int(
            os.getenv("WEBHOOK_TIMEOUT")
            or webhook_dict.get("timeout")
            or 10
        )

        # Agent & Recursion Config
        agent_dict = config_dict.get("agent", {})
        self.recursion_limit = int(
            os.getenv("AGENT_RECURSION_LIMIT")
            or os.getenv("RECURSION_LIMIT")
            or agent_dict.get("recursion_limit")
            or config_dict.get("recursion_limit")
            or 100
        )
        strict_scope_env = os.getenv("STRICT_EMPTY_FILE_SCOPE")
        if strict_scope_env is not None:
            self.strict_empty_file_scope = _parse_bool(strict_scope_env)
        else:
            self.strict_empty_file_scope = _parse_bool(
                agent_dict.get("strict_empty_file_scope", True)
            )

        # CLIP & Image Service Config
        image_dict = config_dict.get("image_service", {})
        self.clip_service_url = normalize_host_url(
            os.getenv("CLIP_SERVICE_URL")
            or image_dict.get("clip_service_url")
            or "http://clip-service:8084"
        ) or "http://clip-service:8084"
        self.image_auto_caption = _parse_bool(
            os.getenv("IMAGE_AUTO_CAPTION")
            if os.getenv("IMAGE_AUTO_CAPTION") is not None
            else image_dict.get("auto_caption", True)
        )
        self.image_auto_ocr = _parse_bool(
            os.getenv("IMAGE_AUTO_OCR")
            if os.getenv("IMAGE_AUTO_OCR") is not None
            else image_dict.get("auto_ocr", True)
        )

        # MCP Tool Server Offloading Config
        mcp_dict = config_dict.get("mcp_server", {})
        self.mcp_tools_enabled = _parse_bool(
            os.getenv("MCP_TOOLS_ENABLED")
            if os.getenv("MCP_TOOLS_ENABLED") is not None
            else mcp_dict.get("enabled", True)
        )
        self.mcp_server_url = normalize_host_url(
            os.getenv("MCP_SERVER_URL")
            or mcp_dict.get("server_url")
            or "http://mcp-server:8003"
        ) or "http://mcp-server:8003"
        self.mcp_timeout = float(
            os.getenv("MCP_TIMEOUT")
            or mcp_dict.get("timeout")
            or 120.0
        )
        self.mcp_fallback_local = _parse_bool(
            os.getenv("MCP_FALLBACK_LOCAL")
            if os.getenv("MCP_FALLBACK_LOCAL") is not None
            else mcp_dict.get("fallback_local", True)
        )

        # Langfuse Observability Config
        lf_dict = config_dict.get("langfuse", {})
        lf_env_enabled = os.getenv("LANGFUSE_ENABLED")
        if lf_env_enabled is not None:
            self.langfuse_enabled = _parse_bool(lf_env_enabled)
        else:
            self.langfuse_enabled = _parse_bool(lf_dict.get("enabled", False))

        self.langfuse_public_key = os.getenv("LANGFUSE_PUBLIC_KEY") or lf_dict.get("public_key") or ""
        self.langfuse_secret_key = os.getenv("LANGFUSE_SECRET_KEY") or lf_dict.get("secret_key") or ""
        self.langfuse_host = (
            os.getenv("LANGFUSE_HOST")
            or os.getenv("LANGFUSE_BASE_URL")
            or os.getenv("LANGFUSE_BASEURL")
            or lf_dict.get("host")
            or "http://langfuse:3000"
        ).strip().strip('"').strip("'")
        self.langfuse_release = os.getenv("LANGFUSE_RELEASE") or lf_dict.get("release") or "0.1.0"
        self.langfuse_environment = os.getenv("LANGFUSE_ENVIRONMENT") or lf_dict.get("environment") or "development"

    @property
    def is_langfuse_active(self) -> bool:
        """Return True if Langfuse is explicitly enabled and keys are present."""
        return bool(self.langfuse_enabled and self.langfuse_public_key and self.langfuse_secret_key)

    def validate(self):
        """Validate crucial parameters."""
        if self.llm_provider == "claude":
            if not self.anthropic_api_key and not os.getenv("ANTHROPIC_API_KEY") and not os.getenv("ANTHROPIC_AUTH_TOKEN"):
                raise ValueError("ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is required for claude provider")
        else:
            if not self.openai_api_key and not os.getenv("OPENAI_API_KEY"):
                raise ValueError("OPENAI_API_KEY is required")

    def get_rag_config(self) -> Dict[str, Any]:
        """Build the config dict consumed by RAG services (llm-utils-rag)."""
        openai_key = os.getenv("OPENAI_API_KEY") or self.openai_api_key

        llm_config: Dict[str, Any] = {
            "provider": self.llm_provider,
            "model": self.llm_model,
            "temperature": self.llm_temperature,
        }
        if self.llm_provider == "claude":
            llm_config["anthropic_api_key"] = self.anthropic_api_key or None
            llm_config["anthropic_api_url"] = self.anthropic_api_url or None
            llm_config["max_tokens"] = self.llm_max_tokens
        else:
            llm_config["openai_api_key"] = self.openai_api_key or None
            llm_config["openai_api_base"] = self.openai_api_base or None
            llm_config["openai"] = {
                "model": self.llm_model,
                "temperature": self.llm_temperature,
                "openai_api_key": self.openai_api_key or None,
                "openai_api_base": self.openai_api_base or None,
            }

        # Extraction / OCR config overrides
        extraction_cfg = copy.deepcopy(self.raw.get("extraction", {}))
        paddle_url = normalize_host_url(
            os.getenv("PADDLE_OCR_API_URL") or os.getenv("OCR_PADDLE_API_URL")
        )
        if paddle_url:
            ocr_cfg = extraction_cfg.setdefault("ocr", {})
            paddle_cfg = ocr_cfg.setdefault("paddle", {})
            paddle_cfg["api_url"] = paddle_url
            paddle_cfg["base_url"] = paddle_url
        elif isinstance(extraction_cfg.get("ocr", {}).get("paddle"), dict):
            p_cfg = extraction_cfg["ocr"]["paddle"]
            if p_cfg.get("api_url"):
                p_cfg["api_url"] = normalize_host_url(p_cfg["api_url"])

        vs_raw = self.raw.get("vector_store", {})
        vector_provider = os.getenv("VECTOR_STORE_PROVIDER") or vs_raw.get("provider", "pgvector")

        return {
            "vector_store": {
                "provider": vector_provider,
                "pgvector": {
                    "host": self.pg_host,
                    "port": self.pg_port,
                    "user": self.pg_user,
                    "password": self.pg_password,
                    "database": self.pg_database,
                },
            },
            "llm": llm_config,
            "embeddings": {
                "provider": "openai",
                "openai": {
                    "model": self.embeddings_model,
                    "openai_api_key": openai_key or "test",
                    "openai_api_base": self._emb_openai_base or None,
                    "check_embedding_ctx_length": False,
                    "tiktoken_enabled": False,
                },
            },
            "retriever": self.raw.get("retriever", {"provider": "hybrid"}),
            "query_transform": self.raw.get("query_transform", {"enabled": False}),
            "adaptive": self.raw.get("adaptive", {"enabled": False}),
            "reranking": self.raw.get(
                "reranking", {"enabled": False, "provider": "flashrank", "top_k": 5}
            ),
            "extraction": extraction_cfg,
            "subagents": self.raw.get("subagents", {"enabled": True, "agents": []}),
            "chunking": self.raw.get("chunking", {}),
            "agent": {
                "recursion_limit": self.recursion_limit,
                "strict_empty_file_scope": self.strict_empty_file_scope,
            },
        }


def load_config(config_path: Path = CONFIG_PATH) -> Settings:
    """Load settings from YAML or return defaults from environment variables."""
    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_dict = yaml.safe_load(f) or {}
                return Settings(config_dict)
        except Exception as e:
            logger.warning(f"Failed to load {config_path.name} ({e}). Using env fallback.")

    return Settings({})


# Global settings instance
settings = load_config()
try:
    settings.validate()
except Exception as e:
    logger.warning(f"Settings validation warning on startup: {e}")
