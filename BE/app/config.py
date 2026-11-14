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

    Resolution order: env var > YAML value > None.
    No hardcoded string defaults. Missing required settings are logged at startup via validate().
    """

    def __init__(self, config_dict: Dict[str, Any]):
        self.raw = config_dict

        # Embeddings Config
        emb_dict = config_dict.get("embeddings", {})
        self.embeddings_provider = os.getenv("EMBEDDINGS_PROVIDER") or emb_dict.get("provider") or None
        self.embeddings_model = (
            os.getenv("EMBEDDINGS_MODEL")
            or emb_dict.get("openai", {}).get("model")
            or None
        )
        self._emb_openai_base = normalize_host_url(
            os.getenv("EMBEDDINGS_OPENAI_API_BASE")
            or os.getenv("OPENAI_API_BASE")
            or os.getenv("OPENAI_BASE_URL")
            or emb_dict.get("openai", {}).get("base_url")
            or None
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
                self.cors_origins = ["*"]
        else:
            self.cors_origins = ["*"]

        # Postgres Config
        pg_dict = config_dict.get("postgres", {})
        self.pg_host = (os.getenv("PG_HOST") or pg_dict.get("host") or None)
        if self.pg_host:
            self.pg_host = self.pg_host.strip()
        self.pg_port = int(os.getenv("PG_PORT") or pg_dict.get("port") or 5432)
        self.pg_user = os.getenv("PG_USER") or pg_dict.get("user") or None
        self.pg_password = os.getenv("PG_PASSWORD") or pg_dict.get("password") or None
        self.pg_database = os.getenv("PG_DATABASE") or pg_dict.get("database") or None

        # MinIO Config
        minio_dict = config_dict.get("minio", {})
        self.minio_endpoint = normalize_host_url(
            os.getenv("MINIO_ENDPOINT") or minio_dict.get("endpoint") or None
        )
        self.minio_access_key = os.getenv("MINIO_ACCESS_KEY") or minio_dict.get("access_key") or None
        self.minio_secret_key = os.getenv("MINIO_SECRET_KEY") or minio_dict.get("secret_key") or None
        self.minio_secure = _parse_bool(os.getenv("MINIO_SECURE") or minio_dict.get("secure") or False)
        self.minio_bucket = os.getenv("MINIO_BUCKET") or minio_dict.get("bucket") or "documents"

        # Message Queue Configuration
        mq_dict = config_dict.get("message_queue", {})
        self.mq_type = os.getenv("MQ_TYPE") or mq_dict.get("type") or None
        self.mq_broker_url = normalize_host_url(
            os.getenv("MQ_BROKER_URL")
            or mq_dict.get("broker_url")
            or None
        )
        self.mq_index_topic = (
            os.getenv("MQ_INDEX_TOPIC")
            or mq_dict.get("index_topic")
            or None
        )
        self.mq_delete_topic = (
            os.getenv("MQ_DELETE_TOPIC")
            or mq_dict.get("delete_topic")
            or None
        )
        self.mq_consumer_group = (
            os.getenv("MQ_CONSUMER_GROUP")
            or mq_dict.get("consumer_group")
            or None
        )
        self.mq_max_retries = int(
            os.getenv("MQ_MAX_RETRIES") or mq_dict.get("max_retries") or 3
        )

        # Webhook Configuration
        webhook_dict = config_dict.get("webhook", {})
        self.webhook_base_url = normalize_host_url(
            os.getenv("WEBHOOK_BASE_URL")
            or webhook_dict.get("base_url")
            or None
        )
        self.webhook_secret = (
            os.getenv("WEBHOOK_SECRET")
            or webhook_dict.get("secret")
            or None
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
            or None
        )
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

        # Voice Service Config (faster-whisper STT + OmniVoice TTS)
        voice_dict = config_dict.get("voice_service", {})
        self.voice_service_url = normalize_host_url(
            os.getenv("VOICE_SERVICE_URL")
            or voice_dict.get("voice_service_url")
            or "http://localhost:8086"
        )
        self.voice_service_timeout = float(
            os.getenv("VOICE_SERVICE_TIMEOUT")
            or voice_dict.get("timeout")
            or 300.0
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
            or None
        )
        self.mcp_timeout = float(
            os.getenv("MCP_TIMEOUT")
            or mcp_dict.get("timeout")
            or 300.0
        )
        self.mcp_fallback_local = _parse_bool(
            os.getenv("MCP_FALLBACK_LOCAL")
            if os.getenv("MCP_FALLBACK_LOCAL") is not None
            else mcp_dict.get("fallback_local", True)
        )

        # Nango Config (Self-Hosted Unified OAuth & Personal Integration Platform)
        nango_dict = config_dict.get("nango", {})
        nango_env_enabled = os.getenv("NANGO_ENABLED")
        if nango_env_enabled is not None:
            self.nango_enabled = _parse_bool(nango_env_enabled)
        else:
            self.nango_enabled = _parse_bool(nango_dict.get("enabled", True))
        self.nango_server_url = normalize_host_url(
            os.getenv("NANGO_SERVER_URL")
            or nango_dict.get("server_url")
            or "http://localhost:3003"
        )
        self.nango_secret_key = (
            os.getenv("NANGO_SECRET_KEY")
            or nango_dict.get("secret_key")
            or ""
        )
        self.nango_mcp_server_url = normalize_host_url(
            os.getenv("NANGO_MCP_SERVER_URL")
            or nango_dict.get("mcp_server_url")
            or "http://localhost:8005"
        )
        self.nango_public_server_url = normalize_host_url(
            os.getenv("NANGO_PUBLIC_SERVER_URL")
            or nango_dict.get("public_server_url")
            or "http://localhost:3003"
        )
        self.nango_public_connect_url = normalize_host_url(
            os.getenv("NANGO_PUBLIC_CONNECT_URL")
            or nango_dict.get("public_connect_url")
            or "http://localhost:3009"
        )

        # Langfuse Observability Config
        lf_dict = config_dict.get("langfuse", {})
        lf_env_enabled = os.getenv("LANGFUSE_ENABLED")
        if lf_env_enabled is not None:
            self.langfuse_enabled = _parse_bool(lf_env_enabled)
        else:
            self.langfuse_enabled = _parse_bool(lf_dict.get("enabled", False))

        self.langfuse_public_key = os.getenv("LANGFUSE_PUBLIC_KEY") or lf_dict.get("public_key") or None
        self.langfuse_secret_key = os.getenv("LANGFUSE_SECRET_KEY") or lf_dict.get("secret_key") or None
        raw_lf_host = (
            os.getenv("LANGFUSE_HOST")
            or os.getenv("LANGFUSE_BASE_URL")
            or os.getenv("LANGFUSE_BASEURL")
            or lf_dict.get("host")
            or None
        )
        self.langfuse_host = raw_lf_host.strip().strip('"').strip("'") if raw_lf_host else None
        self.langfuse_release = os.getenv("LANGFUSE_RELEASE") or lf_dict.get("release") or None
        self.langfuse_environment = os.getenv("LANGFUSE_ENVIRONMENT") or lf_dict.get("environment") or None

    @property
    def is_langfuse_active(self) -> bool:
        """Return True if Langfuse is explicitly enabled and keys are present."""
        return bool(self.langfuse_enabled and self.langfuse_public_key and self.langfuse_secret_key)

    def validate(self):
        """Validate critical infrastructure settings at startup."""
        errors = []
        if not self.pg_host:
            errors.append("PG_HOST is not set (required for PostgreSQL connection)")
        if not self.pg_user:
            errors.append("PG_USER is not set")
        if not self.pg_password:
            errors.append("PG_PASSWORD is not set")
        if not self.pg_database:
            errors.append("PG_DATABASE is not set")
        if not self.minio_endpoint:
            errors.append("MINIO_ENDPOINT is not set (required for file storage)")
        if not self.minio_access_key:
            errors.append("MINIO_ACCESS_KEY is not set")
        if not self.minio_secret_key:
            errors.append("MINIO_SECRET_KEY is not set")
        if not self.minio_bucket:
            errors.append("MINIO_BUCKET is not set")
        if errors:
            for err in errors:
                logger.warning(f"[Config] Missing required setting: {err}")

    def get_rag_config(self) -> Dict[str, Any]:
        """Build the config dict consumed by RAG services (llm-utils-rag)."""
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
            "embeddings": {
                "provider": "openai",
                "openai": {
                    "model": self.embeddings_model,
                    "openai_api_key": os.getenv("OPENAI_API_KEY") or None,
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
