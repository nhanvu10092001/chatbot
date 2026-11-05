"""FastAPI router for Authentication, API Key RBAC, Admin Console, and Upstream Model Sync (localhost:8080/v1/models)."""

from datetime import datetime, timezone
import logging
import os
import secrets
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException, Query
import httpx
from pydantic import BaseModel, Field

from app.config import normalize_host_url, settings
from app.utils.uuid7 import uuid7_str

logger = logging.getLogger("BE.routers.auth_admin_router")

router = APIRouter(prefix="/api", tags=["auth_admin"])

# Default fallback models matching localhost:8080/v1/models
DEFAULT_UPSTREAM_MODELS: List[Dict[str, Any]] = [
    {
        "id": "claude-sonnet-4-6",
        "display_name": "Claude Sonnet 4.6 (Thinking)",
        "owned_by": "anthropic",
        "description": "Smart, balanced model for everyday multimodal, coding & RAG tasks",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 1,
    },
    {
        "id": "claude-opus-4-6-thinking",
        "display_name": "Claude Opus 4.6 (Thinking)",
        "owned_by": "anthropic",
        "description": "Deepest reasoning & complex multi-document synthesis",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 2,
    },
    {
        "id": "claude-opus-4-6",
        "display_name": "Claude Opus 4.6",
        "owned_by": "antigravity",
        "description": "Flagship Claude Opus 4.6 model",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 3,
    },
    {
        "id": "claude-opus-4-7",
        "display_name": "Claude Opus 4.7",
        "owned_by": "antigravity",
        "description": "claude-opus-4-7 -> claude-opus-4-6-thinking",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 4,
    },
    {
        "id": "claude-opus-4-8",
        "display_name": "Claude Opus 4.8",
        "owned_by": "antigravity",
        "description": "claude-opus-4-8 -> claude-opus-4-6-thinking",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 5,
    },
    {
        "id": "claude-haiku-1",
        "display_name": "Claude Haiku 1 (Fast)",
        "owned_by": "antigravity",
        "description": "Fastest responses for daily quick tasks (claude-haiku-1 -> gemini-3.8-flash-tiered)",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 6,
    },
    {
        "id": "claude-haiku-2",
        "display_name": "Claude Haiku 2 (Pro Agent)",
        "owned_by": "antigravity",
        "description": "claude-haiku-2 -> gemini-pro-agent",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 7,
    },
    {
        "id": "claude-haiku-3",
        "display_name": "Claude Haiku 3",
        "owned_by": "antigravity",
        "description": "claude-haiku-3 -> gemini-3.7-flash-tiered",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 8,
    },
    {
        "id": "gemini-4-argon-high",
        "display_name": "Gemini 4 Argon (High)",
        "owned_by": "anthropic",
        "description": "High-reasoning Gemini 4 Argon model",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 9,
    },
    {
        "id": "gemini-4-argon-medium",
        "display_name": "Gemini 4 Argon (Medium)",
        "owned_by": "anthropic",
        "description": "Balanced Gemini 4 Argon model",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 10,
    },
    {
        "id": "gemini-4-argon-low",
        "display_name": "Gemini 4 Argon (Low)",
        "owned_by": "anthropic",
        "description": "Low-latency Gemini 4 Argon model",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 11,
    },
    {
        "id": "gemini-3.8-flash-high",
        "display_name": "Gemini 3.8 Flash (High)",
        "owned_by": "anthropic",
        "description": "High-capability Gemini 3.8 Flash",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 12,
    },
    {
        "id": "gemini-3.8-flash-medium",
        "display_name": "Gemini 3.8 Flash (Medium)",
        "owned_by": "anthropic",
        "description": "Medium Gemini 3.8 Flash",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 13,
    },
    {
        "id": "gemini-3.8-flash-low",
        "display_name": "Gemini 3.8 Flash (Low)",
        "owned_by": "anthropic",
        "description": "Fast Gemini 3.8 Flash",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 14,
    },
    {
        "id": "gemini-3.8-flash-tiered",
        "display_name": "Gemini 3.8 Flash (Tiered)",
        "owned_by": "anthropic",
        "description": "gemini-3.8-flash-tiered",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 15,
    },
    {
        "id": "gemini-3.5-flash-lite",
        "display_name": "Gemini 3.5 Flash Lite",
        "owned_by": "anthropic",
        "description": "Ultra-lightweight Flash model",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 16,
    },
    {
        "id": "gemini-3.1-pro-high",
        "display_name": "Gemini 3.1 Pro (High)",
        "owned_by": "antigravity",
        "description": "gemini-3.1-pro-high -> gemini-pro-agent",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 17,
    },
    {
        "id": "Fable 5 argon",
        "display_name": "Fable 5 Argon",
        "owned_by": "antigravity",
        "description": "Fable 5 argon -> gemini-4-argon-high",
        "supports_thinking": True,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 18,
    },
    {
        "id": "Opus 5 - 3.8 flash",
        "display_name": "Opus 5 (3.8 Flash)",
        "owned_by": "antigravity",
        "description": "Opus 5 - 3.8 flash -> gemini-3.8-flash-tiered",
        "supports_thinking": False,
        "supports_vision": True,
        "is_enabled": True,
        "sort_order": 19,
    },
]

DEFAULT_SEED_KEYS: List[Dict[str, Any]] = [
    {
        "name": "Master Admin Key",
        "key_value": "sk-claude-admin-master-2026",
        "key_prefix": "sk-claude-admin",
        "role": "admin",
        "allowed_models": ["*"],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "name": "Claude Pro Workspace Key (Flagship Models)",
        "key_value": "sk-claude-pro-user-2026",
        "key_prefix": "sk-claude-pro",
        "role": "user",
        "allowed_models": [
            "claude-sonnet-4-6",
            "claude-opus-4-6-thinking",
            "claude-opus-4-6",
            "claude-haiku-1",
            "gemini-4-argon-high",
            "gemini-4-argon-medium",
            "gemini-3.8-flash-high",
        ],
        "default_model": "claude-sonnet-4-6",
        "allowed_tools": ["*"],
        "is_active": True,
    },
    {
        "name": "Claude Fast Daily Key (Haiku & Flash)",
        "key_value": "sk-claude-fast-user-2026",
        "key_prefix": "sk-claude-fast",
        "role": "user",
        "allowed_models": [
            "claude-haiku-1",
            "claude-haiku-2",
            "claude-haiku-3",
            "gemini-3.8-flash-medium",
            "gemini-3.8-flash-low",
            "gemini-3.5-flash-lite",
        ],
        "default_model": "claude-haiku-1",
        "allowed_tools": ["*"],
        "is_active": True,
    },
]

# In-memory cache/fallback when DB is unavailable
_MEMORY_MODELS: Dict[str, Dict[str, Any]] = {m["id"]: dict(m) for m in DEFAULT_UPSTREAM_MODELS}
_MEMORY_KEYS: Dict[str, Dict[str, Any]] = {
    k["key_value"]: {
        "id": uuid7_str(),
        **k,
        "usage_count": 0,
        "last_used_at": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    for k in DEFAULT_SEED_KEYS
}
_SEEDED = False


def get_upstream_base_url() -> str:
    """Resolve the upstream LLM proxy base URL (e.g., http://localhost:8080)."""
    raw = (
        os.getenv("UPSTREAM_PROXY_URL")
        or settings.anthropic_api_url
        or settings.openai_api_base
        or "http://localhost:8080"
    )
    normalized = normalize_host_url(raw) or "http://localhost:8080"
    return normalized.rstrip("/").removesuffix("/v1")


def _infer_display_name(model_id: str, description: str) -> str:
    """Derive a clean human-readable display name for a model."""
    for preset in DEFAULT_UPSTREAM_MODELS:
        if preset["id"] == model_id:
            return preset["display_name"]
    if description and "->" not in description and description != model_id:
        return description
    return model_id.replace("-", " ").title()


def _infer_supports_thinking(model_id: str, description: str) -> bool:
    combined = f"{model_id} {description}".lower()
    return any(
        kw in combined
        for kw in ("thinking", "opus", "sonnet-4", "argon-high", "argon-medium", "flash-high", "pro-high")
    )


async def fetch_live_models_from_proxy() -> List[Dict[str, Any]]:
    """Fetch live models from `http://localhost:8080/v1/models`."""
    base_url = get_upstream_base_url()
    candidate_urls = [
        f"{base_url}/v1/models",
        f"{base_url}/models",
        "http://localhost:8080/v1/models",
    ]
    seen = set()
    urls = []
    for u in candidate_urls:
        if u not in seen:
            seen.add(u)
            urls.append(u)

    async with httpx.AsyncClient(timeout=4.0) as client:
        for url in urls:
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    payload = resp.json()
                    raw_list = payload.get("data", []) if isinstance(payload, dict) else []
                    if raw_list and isinstance(raw_list, list):
                        discovered: List[Dict[str, Any]] = []
                        for idx, item in enumerate(raw_list, start=1):
                            if not isinstance(item, dict) or not item.get("id"):
                                continue
                            mid = str(item["id"]).strip()
                            desc = str(item.get("description") or mid).strip()
                            owned = str(item.get("owned_by") or "anthropic").strip()
                            discovered.append(
                                {
                                    "id": mid,
                                    "display_name": _infer_display_name(mid, desc),
                                    "owned_by": owned,
                                    "description": desc,
                                    "provider_type": settings.llm_provider or "claude",
                                    "supports_thinking": _infer_supports_thinking(mid, desc),
                                    "supports_vision": True,
                                    "is_enabled": True,
                                    "sort_order": idx,
                                }
                            )
                        if discovered:
                            return discovered
            except Exception as e:
                logger.debug(f"Could not fetch live models from {url}: {e}")

    return [dict(m) for m in DEFAULT_UPSTREAM_MODELS]


def ensure_seed_data_sync() -> None:
    """Ensure default models and default Admin/User API keys exist in PostgreSQL."""
    global _SEEDED
    if _SEEDED:
        return
    try:
        from app.database import SessionLocal, engine, Base
        from app.models import ApiKeyRecord, UpstreamModelConfig

        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            existing_models = {m.id for m in db.query(UpstreamModelConfig).all()}
            for m in DEFAULT_UPSTREAM_MODELS:
                if m["id"] not in existing_models:
                    db.add(
                        UpstreamModelConfig(
                            id=m["id"],
                            display_name=m["display_name"],
                            owned_by=m.get("owned_by", "anthropic"),
                            description=m.get("description", ""),
                            provider_type="claude",
                            supports_thinking=bool(m.get("supports_thinking", False)),
                            supports_vision=bool(m.get("supports_vision", True)),
                            is_enabled=bool(m.get("is_enabled", True)),
                            sort_order=int(m.get("sort_order", 100)),
                        )
                    )

            existing_keys = {k.key_value for k in db.query(ApiKeyRecord).all()}
            for k in DEFAULT_SEED_KEYS:
                if k["key_value"] not in existing_keys:
                    db.add(
                        ApiKeyRecord(
                            id=uuid7_str(),
                            name=k["name"],
                            key_value=k["key_value"],
                            key_prefix=k["key_prefix"],
                            role=k["role"],
                            allowed_models=k["allowed_models"],
                            default_model=k["default_model"],
                            allowed_tools=k["allowed_tools"],
                            is_active=k["is_active"],
                        )
                    )
            db.commit()
            _SEEDED = True
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"DB seeding skipped (using in-memory fallback): {e}")


def list_all_models_sync(include_disabled: bool = False) -> List[Dict[str, Any]]:
    """Return all upstream models ordered by sort_order."""
    ensure_seed_data_sync()
    try:
        from app.database import SessionLocal
        from app.models import UpstreamModelConfig

        db = SessionLocal()
        try:
            q = db.query(UpstreamModelConfig)
            if not include_disabled:
                q = q.filter(UpstreamModelConfig.is_enabled.is_(True))
            rows = q.order_by(UpstreamModelConfig.sort_order.asc(), UpstreamModelConfig.id.asc()).all()
            if rows:
                return [
                    {
                        "id": r.id,
                        "name": r.display_name,
                        "display_name": r.display_name,
                        "owned_by": r.owned_by or "anthropic",
                        "description": r.description or "",
                        "provider_type": r.provider_type or "claude",
                        "supports_thinking": bool(r.supports_thinking),
                        "supports_vision": bool(r.supports_vision),
                        "is_enabled": bool(r.is_enabled),
                        "sort_order": r.sort_order or 100,
                    }
                    for r in rows
                ]
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"Using in-memory models fallback: {e}")

    items = list(_MEMORY_MODELS.values())
    if not include_disabled:
        items = [m for m in items if m.get("is_enabled", True)]
    items.sort(key=lambda m: (m.get("sort_order", 100), m["id"]))
    return [{**m, "name": m["display_name"]} for m in items]


def verify_api_key_and_resolve_models(
    api_key: Optional[str],
    increment_usage: bool = False,
) -> Dict[str, Any]:
    """Validate an API key and return its profile + accessible models list.

    If `api_key` is None or empty, falls back to the default Pro User key or unrestricted mode for backward compatibility.
    """
    ensure_seed_data_sync()
    all_enabled_models = list_all_models_sync(include_disabled=False)
    clean_key = (api_key or "").strip()

    if not clean_key:
        default_m = all_enabled_models[0]["id"] if all_enabled_models else settings.llm_model
        return {
            "valid": True,
            "id": "default",
            "name": "Default Workspace Session",
            "api_key": "",
            "role": "user",
            "allowed_models": ["*"],
            "default_model": default_m,
            "allowed_tools": ["*"],
            "models": all_enabled_models,
        }

    try:
        from app.database import SessionLocal
        from app.models import ApiKeyRecord

        db = SessionLocal()
        try:
            rec = db.query(ApiKeyRecord).filter(ApiKeyRecord.key_value == clean_key).first()
            if rec:
                if not rec.is_active:
                    return {"valid": False, "error": "API Key has been disabled by Administrator."}
                if increment_usage:
                    rec.usage_count = (rec.usage_count or 0) + 1
                    rec.last_used_at = datetime.now(timezone.utc)
                    db.commit()

                allowed_list = rec.allowed_models or ["*"]
                if "*" in allowed_list or rec.role == "admin":
                    filtered_models = all_enabled_models
                else:
                    allowed_set = set(allowed_list)
                    filtered_models = [m for m in all_enabled_models if m["id"] in allowed_set]

                default_m = rec.default_model
                if not default_m or not any(m["id"] == default_m for m in filtered_models):
                    default_m = filtered_models[0]["id"] if filtered_models else settings.llm_model

                return {
                    "valid": True,
                    "id": rec.id,
                    "name": rec.name,
                    "api_key": rec.key_value,
                    "role": rec.role,
                    "allowed_models": allowed_list,
                    "default_model": default_m,
                    "allowed_tools": rec.allowed_tools or ["*"],
                    "usage_count": rec.usage_count or 0,
                    "models": filtered_models,
                }
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"DB API key lookup fallback to memory: {e}")
        mem = _MEMORY_KEYS.get(clean_key)
        if mem:
            if not mem.get("is_active", True):
                return {"valid": False, "error": "API Key has been disabled by Administrator."}
            allowed_list = mem.get("allowed_models") or ["*"]
            if "*" in allowed_list or mem.get("role") == "admin":
                filtered_models = all_enabled_models
            else:
                allowed_set = set(allowed_list)
                filtered_models = [m for m in all_enabled_models if m["id"] in allowed_set]
            default_m = mem.get("default_model") or (filtered_models[0]["id"] if filtered_models else settings.llm_model)
            return {
                "valid": True,
                "id": mem["id"],
                "name": mem["name"],
                "api_key": mem["key_value"],
                "role": mem["role"],
                "allowed_models": allowed_list,
                "default_model": default_m,
                "allowed_tools": mem.get("allowed_tools") or ["*"],
                "usage_count": mem.get("usage_count", 0),
                "models": filtered_models,
            }

    return {
        "valid": False,
        "error": "Invalid API Key. Please check your key or contact the Administrator.",
    }


def extract_api_key_from_headers(
    x_api_key: Optional[str] = None,
    authorization: Optional[str] = None,
    query_key: Optional[str] = None,
) -> Optional[str]:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if authorization and authorization.strip():
        auth = authorization.strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return auth
    if query_key and query_key.strip():
        return query_key.strip()
    return None


# =====================================================================
# Schemas
# =====================================================================


class LoginRequest(BaseModel):
    api_key: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None


class CreateApiKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    role: str = Field(default="user", description="'user' or 'admin'")
    allowed_models: List[str] = Field(default_factory=lambda: ["*"])
    default_model: Optional[str] = "claude-sonnet-4-6"
    allowed_tools: List[str] = Field(default_factory=lambda: ["*"])
    custom_key: Optional[str] = None


class UpdateApiKeyRequest(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    allowed_models: Optional[List[str]] = None
    default_model: Optional[str] = None
    allowed_tools: Optional[List[str]] = None
    is_active: Optional[bool] = None


class UpdateModelConfigRequest(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    supports_thinking: Optional[bool] = None
    supports_vision: Optional[bool] = None
    is_enabled: Optional[bool] = None
    sort_order: Optional[int] = None


class UpdateUpstreamSettingsRequest(BaseModel):
    upstream_url: Optional[str] = None
    default_model: Optional[str] = None
    temperature: Optional[float] = None


# =====================================================================
# Auth Endpoints
# =====================================================================


@router.post("/auth/login")
async def login(req: LoginRequest):
    """Authenticate either via API Key or Admin Username/Password."""
    ensure_seed_data_sync()

    # Mode 1: Admin Username + Password login
    if req.username or req.password:
        admin_user = os.getenv("ADMIN_USERNAME", "admin").strip()
        admin_pass = os.getenv("ADMIN_PASSWORD", "admin123").strip()
        if (req.username or "").strip() == admin_user and (req.password or "").strip() == admin_pass:
            res = verify_api_key_and_resolve_models("sk-claude-admin-master-2026", increment_usage=False)
            if res.get("valid"):
                return res
            # Fallback if master key was renamed
            all_models = list_all_models_sync(include_disabled=False)
            return {
                "valid": True,
                "id": "admin-master",
                "name": "System Administrator",
                "api_key": "sk-claude-admin-master-2026",
                "role": "admin",
                "allowed_models": ["*"],
                "default_model": all_models[0]["id"] if all_models else "claude-sonnet-4-6",
                "allowed_tools": ["*"],
                "models": all_models,
            }
        raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu Admin không chính xác.")

    # Mode 2: API Key login
    if not req.api_key or not req.api_key.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập API Key để đăng nhập.")

    res = verify_api_key_and_resolve_models(req.api_key.strip(), increment_usage=False)
    if not res.get("valid"):
        raise HTTPException(status_code=401, detail=res.get("error", "API Key không hợp lệ."))
    return res


@router.get("/auth/me")
async def get_current_user(
    x_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    api_key: Optional[str] = Query(default=None),
):
    """Verify current session API key and return allowed models."""
    resolved_key = extract_api_key_from_headers(x_api_key, authorization, api_key)
    res = verify_api_key_and_resolve_models(resolved_key, increment_usage=False)
    if not res.get("valid"):
        raise HTTPException(status_code=401, detail=res.get("error", "Unauthorized"))
    return res


@router.get("/auth/demo-keys")
async def get_demo_keys():
    """Return available quick-start keys for local evaluation and testing."""
    ensure_seed_data_sync()
    try:
        from app.database import SessionLocal
        from app.models import ApiKeyRecord

        db = SessionLocal()
        try:
            rows = db.query(ApiKeyRecord).filter(ApiKeyRecord.is_active.is_(True)).order_by(ApiKeyRecord.created_at.asc()).all()
            if rows:
                return {
                    "keys": [
                        {
                            "id": r.id,
                            "name": r.name,
                            "key_value": r.key_value,
                            "role": r.role,
                            "allowed_models": r.allowed_models or ["*"],
                            "default_model": r.default_model,
                        }
                        for r in rows
                    ]
                }
        finally:
            db.close()
    except Exception:
        pass

    return {
        "keys": [
            {
                "id": k["id"],
                "name": k["name"],
                "key_value": k["key_value"],
                "role": k["role"],
                "allowed_models": k["allowed_models"],
                "default_model": k["default_model"],
            }
            for k in _MEMORY_KEYS.values()
        ]
    }


# =====================================================================
# Admin Console Endpoints
# =====================================================================


@router.get("/admin/overview")
async def admin_overview():
    """Return comprehensive system metrics for the Admin Console dashboard."""
    ensure_seed_data_sync()
    models = list_all_models_sync(include_disabled=True)
    enabled_models = [m for m in models if m.get("is_enabled", True)]

    total_keys = 0
    active_keys = 0
    total_requests = 0
    indexed_files = 0
    memories_count = 0
    tasks_count = 0
    projects_count = 0
    custom_skills_count = 0

    try:
        from app.database import SessionLocal
        from app.models import (
            ApiKeyRecord,
            CustomSkill,
            DailyTask,
            ProjectWorkspace,
            StorageFile,
            UserMemory,
        )

        db = SessionLocal()
        try:
            keys = db.query(ApiKeyRecord).all()
            total_keys = len(keys)
            active_keys = sum(1 for k in keys if k.is_active)
            total_requests = sum((k.usage_count or 0) for k in keys)
            indexed_files = db.query(StorageFile).filter(StorageFile.status != "deleted").count()
            memories_count = db.query(UserMemory).count()
            tasks_count = db.query(DailyTask).count()
            projects_count = db.query(ProjectWorkspace).count()
            custom_skills_count = db.query(CustomSkill).count()
        finally:
            db.close()
    except Exception:
        total_keys = len(_MEMORY_KEYS)
        active_keys = sum(1 for k in _MEMORY_KEYS.values() if k.get("is_active", True))

    return {
        "upstream_url": get_upstream_base_url(),
        "default_model": settings.llm_model,
        "total_models": len(models),
        "enabled_models": len(enabled_models),
        "total_keys": total_keys,
        "active_keys": active_keys,
        "total_requests": total_requests,
        "indexed_files": indexed_files,
        "memories_count": memories_count,
        "tasks_count": tasks_count,
        "projects_count": projects_count,
        "custom_skills_count": custom_skills_count,
    }


@router.get("/admin/models")
async def admin_list_models():
    """List all upstream models (including disabled ones) for Admin management."""
    return {
        "upstream_url": get_upstream_base_url(),
        "models": list_all_models_sync(include_disabled=True),
    }


@router.post("/admin/models/sync")
async def admin_sync_models():
    """Live-sync models from `http://localhost:8080/v1/models` into PostgreSQL."""
    ensure_seed_data_sync()
    live_models = await fetch_live_models_from_proxy()

    try:
        from app.database import SessionLocal
        from app.models import UpstreamModelConfig

        db = SessionLocal()
        try:
            existing_map = {m.id: m for m in db.query(UpstreamModelConfig).all()}
            for m in live_models:
                mid = m["id"]
                if mid in existing_map:
                    rec = existing_map[mid]
                    rec.owned_by = m.get("owned_by", rec.owned_by)
                    if not rec.description:
                        rec.description = m.get("description", "")
                else:
                    db.add(
                        UpstreamModelConfig(
                            id=mid,
                            display_name=m["display_name"],
                            owned_by=m.get("owned_by", "anthropic"),
                            description=m.get("description", ""),
                            provider_type=m.get("provider_type", "claude"),
                            supports_thinking=bool(m.get("supports_thinking", False)),
                            supports_vision=bool(m.get("supports_vision", True)),
                            is_enabled=True,
                            sort_order=int(m.get("sort_order", 100)),
                        )
                    )
                _MEMORY_MODELS[mid] = dict(m)
            db.commit()
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"Synced models to memory fallback: {e}")
        for m in live_models:
            _MEMORY_MODELS[m["id"]] = dict(m)

    all_models = list_all_models_sync(include_disabled=True)
    return {
        "synced_count": len(live_models),
        "total_models": len(all_models),
        "upstream_url": get_upstream_base_url(),
        "models": all_models,
    }


@router.patch("/admin/models/{model_id:path}")
async def admin_update_model(model_id: str, req: UpdateModelConfigRequest):
    """Update model display name, enabled state, or capabilities in Admin Console."""
    ensure_seed_data_sync()
    clean_id = model_id.strip()

    try:
        from app.database import SessionLocal
        from app.models import UpstreamModelConfig

        db = SessionLocal()
        try:
            rec = db.query(UpstreamModelConfig).filter(UpstreamModelConfig.id == clean_id).first()
            if not rec:
                raise HTTPException(status_code=404, detail=f"Model '{clean_id}' not found")
            if req.display_name is not None:
                rec.display_name = req.display_name.strip()
            if req.description is not None:
                rec.description = req.description.strip()
            if req.supports_thinking is not None:
                rec.supports_thinking = bool(req.supports_thinking)
            if req.supports_vision is not None:
                rec.supports_vision = bool(req.supports_vision)
            if req.is_enabled is not None:
                rec.is_enabled = bool(req.is_enabled)
            if req.sort_order is not None:
                rec.sort_order = int(req.sort_order)
            db.commit()
            db.refresh(rec)
            return {
                "id": rec.id,
                "name": rec.display_name,
                "display_name": rec.display_name,
                "owned_by": rec.owned_by,
                "description": rec.description,
                "supports_thinking": bool(rec.supports_thinking),
                "supports_vision": bool(rec.supports_vision),
                "is_enabled": bool(rec.is_enabled),
                "sort_order": rec.sort_order,
            }
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        if clean_id not in _MEMORY_MODELS:
            raise HTTPException(status_code=404, detail=f"Model '{clean_id}' not found")
        m = _MEMORY_MODELS[clean_id]
        if req.display_name is not None:
            m["display_name"] = req.display_name.strip()
        if req.description is not None:
            m["description"] = req.description.strip()
        if req.supports_thinking is not None:
            m["supports_thinking"] = bool(req.supports_thinking)
        if req.supports_vision is not None:
            m["supports_vision"] = bool(req.supports_vision)
        if req.is_enabled is not None:
            m["is_enabled"] = bool(req.is_enabled)
        return {**m, "name": m["display_name"]}


@router.get("/admin/api-keys")
async def admin_list_api_keys():
    """List all API keys and their assigned model entitlements."""
    ensure_seed_data_sync()
    try:
        from app.database import SessionLocal
        from app.models import ApiKeyRecord

        db = SessionLocal()
        try:
            rows = db.query(ApiKeyRecord).order_by(ApiKeyRecord.created_at.desc()).all()
            return {
                "api_keys": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "key_value": r.key_value,
                        "key_prefix": r.key_prefix,
                        "role": r.role,
                        "allowed_models": r.allowed_models or ["*"],
                        "default_model": r.default_model,
                        "allowed_tools": r.allowed_tools or ["*"],
                        "is_active": bool(r.is_active),
                        "usage_count": r.usage_count or 0,
                        "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in rows
                ]
            }
        finally:
            db.close()
    except Exception:
        return {"api_keys": list(_MEMORY_KEYS.values())}


@router.post("/admin/api-keys")
async def admin_create_api_key(req: CreateApiKeyRequest):
    """Create a new API key and assign specific models from `localhost:8080`."""
    ensure_seed_data_sync()
    raw_key = (
        req.custom_key.strip()
        if req.custom_key and req.custom_key.strip()
        else f"sk-claude-{secrets.token_urlsafe(18)}"
    )
    prefix = raw_key[:14]
    role = "admin" if req.role == "admin" else "user"
    allowed_models = req.allowed_models if req.allowed_models else ["*"]
    default_model = req.default_model or (
        allowed_models[0] if allowed_models and allowed_models[0] != "*" else "claude-sonnet-4-6"
    )

    new_id = uuid7_str()
    try:
        from app.database import SessionLocal
        from app.models import ApiKeyRecord

        db = SessionLocal()
        try:
            existing = db.query(ApiKeyRecord).filter(ApiKeyRecord.key_value == raw_key).first()
            if existing:
                raise HTTPException(status_code=400, detail="API Key value already exists.")
            rec = ApiKeyRecord(
                id=new_id,
                name=req.name.strip(),
                key_value=raw_key,
                key_prefix=prefix,
                role=role,
                allowed_models=allowed_models,
                default_model=default_model,
                allowed_tools=req.allowed_tools or ["*"],
                is_active=True,
                usage_count=0,
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return {
                "id": rec.id,
                "name": rec.name,
                "key_value": rec.key_value,
                "key_prefix": rec.key_prefix,
                "role": rec.role,
                "allowed_models": rec.allowed_models,
                "default_model": rec.default_model,
                "allowed_tools": rec.allowed_tools,
                "is_active": bool(rec.is_active),
                "usage_count": rec.usage_count,
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
            }
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        item = {
            "id": new_id,
            "name": req.name.strip(),
            "key_value": raw_key,
            "key_prefix": prefix,
            "role": role,
            "allowed_models": allowed_models,
            "default_model": default_model,
            "allowed_tools": req.allowed_tools or ["*"],
            "is_active": True,
            "usage_count": 0,
            "last_used_at": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        _MEMORY_KEYS[raw_key] = item
        return item


@router.patch("/admin/api-keys/{key_id}")
async def admin_update_api_key(key_id: str, req: UpdateApiKeyRequest):
    """Update an API key's name, role, allowed models, default model, or active status."""
    ensure_seed_data_sync()
    try:
        from app.database import SessionLocal
        from app.models import ApiKeyRecord

        db = SessionLocal()
        try:
            rec = db.query(ApiKeyRecord).filter(ApiKeyRecord.id == key_id).first()
            if not rec:
                raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")
            if req.name is not None:
                rec.name = req.name.strip()
            if req.role is not None:
                rec.role = "admin" if req.role == "admin" else "user"
            if req.allowed_models is not None:
                rec.allowed_models = req.allowed_models
            if req.default_model is not None:
                rec.default_model = req.default_model
            if req.allowed_tools is not None:
                rec.allowed_tools = req.allowed_tools
            if req.is_active is not None:
                rec.is_active = bool(req.is_active)
            db.commit()
            db.refresh(rec)
            return {
                "id": rec.id,
                "name": rec.name,
                "key_value": rec.key_value,
                "key_prefix": rec.key_prefix,
                "role": rec.role,
                "allowed_models": rec.allowed_models,
                "default_model": rec.default_model,
                "allowed_tools": rec.allowed_tools,
                "is_active": bool(rec.is_active),
                "usage_count": rec.usage_count or 0,
            }
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        for k, v in _MEMORY_KEYS.items():
            if v.get("id") == key_id:
                if req.name is not None:
                    v["name"] = req.name.strip()
                if req.role is not None:
                    v["role"] = "admin" if req.role == "admin" else "user"
                if req.allowed_models is not None:
                    v["allowed_models"] = req.allowed_models
                if req.default_model is not None:
                    v["default_model"] = req.default_model
                if req.allowed_tools is not None:
                    v["allowed_tools"] = req.allowed_tools
                if req.is_active is not None:
                    v["is_active"] = bool(req.is_active)
                return v
        raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")


@router.delete("/admin/api-keys/{key_id}")
async def admin_delete_api_key(key_id: str):
    """Delete an API key by UUIDv7 ID."""
    ensure_seed_data_sync()
    try:
        from app.database import SessionLocal
        from app.models import ApiKeyRecord

        db = SessionLocal()
        try:
            rec = db.query(ApiKeyRecord).filter(ApiKeyRecord.id == key_id).first()
            if not rec:
                raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")
            db.delete(rec)
            db.commit()
            return {"deleted": True, "id": key_id}
        finally:
            db.close()
    except HTTPException:
        raise
    except Exception:
        for k in list(_MEMORY_KEYS.keys()):
            if _MEMORY_KEYS[k].get("id") == key_id:
                del _MEMORY_KEYS[k]
                return {"deleted": True, "id": key_id}
        raise HTTPException(status_code=404, detail=f"API key '{key_id}' not found")


@router.get("/admin/settings")
async def admin_get_settings():
    """Return upstream proxy configuration and runtime model settings."""
    return {
        "upstream_url": get_upstream_base_url(),
        "provider": settings.llm_provider,
        "default_model": settings.llm_model,
        "temperature": settings.llm_temperature,
        "recursion_limit": settings.recursion_limit,
    }


@router.put("/admin/settings")
async def admin_update_settings(req: UpdateUpstreamSettingsRequest):
    """Update runtime upstream proxy URL, default model, or temperature."""
    from app.agent.llm import clear_llm_cache

    if req.upstream_url is not None and req.upstream_url.strip():
        clean_url = normalize_host_url(req.upstream_url.strip())
        settings.anthropic_api_url = clean_url
        settings.openai_api_base = f"{clean_url.rstrip('/')}/v1" if not clean_url.endswith("/v1") else clean_url
        os.environ["UPSTREAM_PROXY_URL"] = clean_url
    if req.default_model is not None and req.default_model.strip():
        settings.llm_model = req.default_model.strip()
    if req.temperature is not None:
        settings.llm_temperature = float(req.temperature)

    clear_llm_cache()
    return await admin_get_settings()
