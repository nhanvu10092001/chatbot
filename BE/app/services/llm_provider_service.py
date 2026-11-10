"""Service for LangChain-compatible LLM Provider discovery, live model listing, and multi-tenant model instantiation."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from fastapi import HTTPException

logger = logging.getLogger("BE.services.llm_provider_service")

# Master catalog of supported LangChain ecosystem providers
SUPPORTED_PROVIDERS: Dict[str, Dict[str, Any]] = {
    "openai": {
        "id": "openai",
        "name": "OpenAI",
        "default_host": "https://api.openai.com/v1",
        "requires_api_key": True,
        "description": "Các mô hình GPT-4o, GPT-4o-mini, o1, o3-mini từ OpenAI",
        "key_prefix_hint": "sk-...",
    },
    "anthropic": {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "default_host": "https://api.anthropic.com",
        "requires_api_key": True,
        "description": "Mô hình Claude 3.5 Sonnet, Claude 3.5 Haiku, Claude 3 Opus",
        "key_prefix_hint": "sk-ant-...",
    },
    "google_genai": {
        "id": "google_genai",
        "name": "Google Gemini",
        "default_host": "https://generativelanguage.googleapis.com",
        "requires_api_key": True,
        "description": "Mô hình Gemini 2.0 Flash, Gemini 1.5 Pro, Gemini 1.5 Flash",
        "key_prefix_hint": "AIza...",
    },
    "groq": {
        "id": "groq",
        "name": "Groq",
        "default_host": "https://api.groq.com/openai/v1",
        "requires_api_key": True,
        "description": "Suy luận siêu tốc trên chip LPU (Llama 3.3, Mixtral, DeepSeek Distill)",
        "key_prefix_hint": "gsk_...",
    },
    "mistral": {
        "id": "mistral",
        "name": "Mistral AI",
        "default_host": "https://api.mistral.ai/v1",
        "requires_api_key": True,
        "description": "Mô hình Mistral Large, Codestral, Mistral Small, Pixtral",
        "key_prefix_hint": "...",
    },
    "ollama": {
        "id": "ollama",
        "name": "Ollama (Local / Remote)",
        "default_host": "http://localhost:11434",
        "requires_api_key": False,
        "description": "Mô hình mã nguồn mở chạy local/remote (Llama 3.2, Qwen 2.5, DeepSeek R1)",
        "key_prefix_hint": "Không bắt buộc",
    },
    "deepseek": {
        "id": "deepseek",
        "name": "DeepSeek",
        "default_host": "https://api.deepseek.com",
        "requires_api_key": True,
        "description": "DeepSeek-V3 (chat) và DeepSeek-R1 (suy luận sâu) chính hãng",
        "key_prefix_hint": "sk-...",
    },
    "openrouter": {
        "id": "openrouter",
        "name": "OpenRouter",
        "default_host": "https://openrouter.ai/api/v1",
        "requires_api_key": True,
        "description": "Cổng kết nối hơn 200+ mô hình hàng đầu thế giới",
        "key_prefix_hint": "sk-or-...",
    },
    "together": {
        "id": "together",
        "name": "Together AI",
        "default_host": "https://api.together.xyz/v1",
        "requires_api_key": True,
        "description": "Mô hình Llama 3.1, Qwen và các checkpoint opensource trên Together Cloud",
        "key_prefix_hint": "...",
    },
    "custom_openai": {
        "id": "custom_openai",
        "name": "Custom OpenAI-Compatible",
        "default_host": "http://localhost:8000/v1",
        "requires_api_key": False,
        "description": "Tương thích API OpenAI (vLLM, LM Studio, LiteLLM, FastChat, TGI)",
        "key_prefix_hint": "Tùy chọn",
    },
}


def get_supported_providers_list() -> List[Dict[str, Any]]:
    """Return public list of supported providers with metadata directly from the database."""
    try:
        from app.database import SessionLocal
        from app.models.auth import LLMProviderConfig
        from sqlalchemy import select

        with SessionLocal() as db:
            stmt = (
                select(LLMProviderConfig)
                .where(LLMProviderConfig.is_enabled == True)
                .order_by(LLMProviderConfig.sort_order.asc(), LLMProviderConfig.name.asc())
            )
            rows = db.execute(stmt).scalars().all()
            if rows:
                return [
                    {
                        "id": r.id,
                        "name": r.name,
                        "default_host": r.default_host,
                        "requires_api_key": r.requires_api_key,
                        "key_prefix_hint": r.key_prefix_hint or "",
                        "description": r.description or "",
                        "icon": r.icon or "bot",
                        "sort_order": r.sort_order,
                    }
                    for r in rows
                ]
    except Exception as e:
        logger.debug(f"Could not load providers from DB: {e}; falling back to catalog")

    return list(SUPPORTED_PROVIDERS.values())


def get_provider_meta(provider_id: str) -> Optional[Dict[str, Any]]:
    """Get provider metadata by ID from DB (with fallback to master catalog)."""
    p = (provider_id or "").strip().lower()
    if not p:
        return None
    try:
        from app.database import SessionLocal
        from app.models.auth import LLMProviderConfig
        from sqlalchemy import select

        with SessionLocal() as db:
            stmt = select(LLMProviderConfig).where(LLMProviderConfig.id == p)
            row = db.execute(stmt).scalars().first()
            if row:
                return {
                    "id": row.id,
                    "name": row.name,
                    "default_host": row.default_host,
                    "requires_api_key": row.requires_api_key,
                    "key_prefix_hint": row.key_prefix_hint or "",
                    "description": row.description or "",
                    "icon": row.icon or "bot",
                    "sort_order": row.sort_order,
                }
    except Exception:
        pass
    return SUPPORTED_PROVIDERS.get(p)


def mask_api_key(key: Optional[str]) -> str:
    """Mask an API key for safe display (e.g. sk-proj-••••••••abcd)."""
    clean = (key or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "••••••••"
    return f"{clean[:4]}••••••••{clean[-4:]}"


async def fetch_provider_models(
    provider: str,
    host: Optional[str] = None,
    api_key: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Query live upstream endpoint of the specified provider to retrieve available models.

    Strict Guardrail: Users are NOT allowed to arbitrarily type a model name.
    Models MUST be retrieved directly from the provider's API.
    """
    p = (provider or "").strip().lower()
    meta = get_provider_meta(p)
    if not meta:
        raise HTTPException(
            status_code=400,
            detail=f"Nhà cung cấp '{provider}' không được hỗ trợ. Vui lòng chọn trong danh sách được hỗ trợ.",
        )
    clean_host = (host or "").strip() or meta["default_host"]
    clean_host = clean_host.rstrip("/")
    clean_key = (api_key or "").strip()

    if meta["requires_api_key"] and not clean_key:
        raise HTTPException(
            status_code=400,
            detail=f"Nhà cung cấp {meta['name']} yêu cầu bạn phải nhập API Key để lấy danh sách models.",
        )

    timeout = httpx.Timeout(12.0, connect=6.0)

    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            if p == "anthropic":
                return await _fetch_anthropic_models(client, clean_host, clean_key)
            elif p == "google_genai":
                return await _fetch_gemini_models(client, clean_host, clean_key)
            elif p == "ollama":
                return await _fetch_ollama_models(client, clean_host)
            else:
                # Standard OpenAI-compatible format (OpenAI, Groq, Mistral, DeepSeek, OpenRouter, Together, Custom)
                return await _fetch_openai_compatible_models(client, p, clean_host, clean_key)
    except httpx.ConnectError as e:
        logger.warning(f"Connection error to {p} at {clean_host}: {e}")
        raise HTTPException(
            status_code=502,
            detail=f"Không thể kết nối đến máy chủ {meta['name']} tại '{clean_host}'. Vui lòng kiểm tra lại Host / Endpoint hoặc tường lửa.",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail=f"Quá thời gian chờ phản hồi từ {meta['name']}. Vui lòng thử lại sau.",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error fetching models from {p}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Lỗi khi truy vấn danh sách models từ {meta['name']}: {str(e)}",
        )


async def _fetch_anthropic_models(
    client: httpx.AsyncClient, host: str, api_key: str
) -> List[Dict[str, Any]]:
    """Fetch models from Anthropic Claude API."""
    url = f"{host}/v1/models" if not host.endswith("/v1") else f"{host}/models"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }
    resp = await client.get(url, headers=headers)
    if resp.status_code == 401:
        raise HTTPException(status_code=401, detail="API Key của Anthropic không chính xác hoặc đã hết hạn.")
    if resp.status_code != 200:
        # Fallback to curated Anthropic models if /v1/models is restricted or proxy doesn't implement it
        return _get_fallback_anthropic_models()

    try:
        data = resp.json().get("data", [])
        models = []
        for item in data:
            mid = item.get("id") or item.get("name")
            if not mid:
                continue
            display_name = item.get("display_name") or mid
            models.append(
                {
                    "id": mid,
                    "name": display_name,
                    "description": f"Anthropic {display_name}",
                    "supports_vision": "sonnet" in mid.lower() or "opus" in mid.lower() or "3-5" in mid.lower(),
                    "supports_thinking": "3-7" in mid.lower() or "thinking" in mid.lower(),
                }
            )
        return models if models else _get_fallback_anthropic_models()
    except Exception:
        return _get_fallback_anthropic_models()


def _get_fallback_anthropic_models() -> List[Dict[str, Any]]:
    return [
        {
            "id": "claude-3-5-sonnet-20241022",
            "name": "Claude 3.5 Sonnet (Latest)",
            "description": "Mô hình thông minh và cân bằng nhất của Anthropic",
            "supports_vision": True,
            "supports_thinking": False,
        },
        {
            "id": "claude-3-5-haiku-20241022",
            "name": "Claude 3.5 Haiku",
            "description": "Tốc độ phản hồi cực nhanh, tối ưu chi phí",
            "supports_vision": True,
            "supports_thinking": False,
        },
        {
            "id": "claude-3-opus-20240229",
            "name": "Claude 3 Opus",
            "description": "Mô hình lý luận phức tạp, phân tích sâu",
            "supports_vision": True,
            "supports_thinking": False,
        },
    ]


async def _fetch_gemini_models(
    client: httpx.AsyncClient, host: str, api_key: str
) -> List[Dict[str, Any]]:
    """Fetch models from Google Gemini API."""
    url = f"{host}/v1beta/models?key={api_key}"
    resp = await client.get(url)
    if resp.status_code in (400, 401, 403):
        raise HTTPException(
            status_code=401,
            detail="Google Gemini API Key không hợp lệ hoặc không có quyền truy cập.",
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=resp.status_code,
            detail=f"Lỗi từ Google Gemini API: {resp.text[:150]}",
        )

    payload = resp.json()
    raw_models = payload.get("models", [])
    result = []
    for item in raw_models:
        name = item.get("name", "")
        # Filter for models that support text generation
        methods = item.get("supportedGenerationMethods", [])
        if "generateContent" not in methods:
            continue
        model_id = name.removeprefix("models/")
        # Filter out embedding / aqa / imagen models
        if "embed" in model_id.lower() or "imagen" in model_id.lower() or "aqa" in model_id.lower():
            continue

        disp_name = item.get("displayName") or model_id
        result.append(
            {
                "id": model_id,
                "name": disp_name,
                "description": item.get("description", f"Mô hình {disp_name}"),
                "supports_vision": "flash" in model_id.lower() or "pro" in model_id.lower(),
                "supports_thinking": "thinking" in model_id.lower() or "2.0-flash-thinking" in model_id.lower(),
            }
        )
    # Sort with 2.0 / 1.5 first
    result.sort(key=lambda m: ("2.0" in m["id"] or "1.5" in m["id"], m["id"]), reverse=True)
    if not result:
        raise HTTPException(status_code=404, detail="Không tìm thấy model chat nào khả dụng trong tài khoản Gemini của bạn.")
    return result


async def _fetch_ollama_models(client: httpx.AsyncClient, host: str) -> List[Dict[str, Any]]:
    """Fetch models from local or remote Ollama server."""
    url = f"{host}/api/tags"
    try:
        resp = await client.get(url)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Không thể kết nối đến Ollama tại '{host}'. Vui lòng kiểm tra lại dịch vụ Ollama đã chạy chưa (`ollama serve`). Chi tiết: {str(e)}",
        )

    if resp.status_code != 200:
        raise HTTPException(
            status_code=resp.status_code,
            detail=f"Ollama trả về mã lỗi HTTP {resp.status_code}: {resp.text[:100]}",
        )

    payload = resp.json()
    raw_models = payload.get("models", [])
    if not raw_models:
        raise HTTPException(
            status_code=404,
            detail="Ollama chưa có mô hình nào được tải về. Vui lòng chạy lệnh `ollama pull <tên_model>` (ví dụ: `ollama pull llama3.2`) trên máy trước.",
        )

    result = []
    for item in raw_models:
        name = item.get("name")
        if not name:
            continue
        details = item.get("details", {})
        param_size = details.get("parameter_size", "")
        family = details.get("family", "")
        desc = f"Ollama {family} ({param_size})" if param_size else f"Ollama {name}"
        result.append(
            {
                "id": name,
                "name": name,
                "description": desc,
                "supports_vision": "vision" in name.lower() or "llava" in name.lower() or "pixtral" in name.lower(),
                "supports_thinking": "r1" in name.lower() or "reason" in name.lower(),
            }
        )
    return result


async def _fetch_openai_compatible_models(
    client: httpx.AsyncClient,
    provider: str,
    host: str,
    api_key: str,
) -> List[Dict[str, Any]]:
    """Fetch models from any OpenAI-compatible endpoint."""
    headers: Dict[str, str] = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    candidate_urls = []
    if host.endswith("/v1"):
        candidate_urls = [f"{host}/models", f"{host.removesuffix('/v1')}/models"]
    else:
        candidate_urls = [f"{host}/v1/models", f"{host}/models"]

    last_error = None
    for url in candidate_urls:
        try:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 401:
                raise HTTPException(
                    status_code=401,
                    detail=f"API Key cho {SUPPORTED_PROVIDERS.get(provider, {}).get('name', provider)} không hợp lệ hoặc đã bị vô hiệu hóa.",
                )
            if resp.status_code == 200:
                payload = resp.json()
                raw_data = payload.get("data", []) if isinstance(payload, dict) else payload
                if not isinstance(raw_data, list):
                    continue

                models = []
                for item in raw_data:
                    mid = item.get("id") if isinstance(item, dict) else str(item)
                    if not mid:
                        continue
                    # Filter out embeddings, tts, whisper, dall-e for cleaner list
                    mid_lower = mid.lower()
                    if (
                        "embed" in mid_lower
                        or "tts" in mid_lower
                        or "whisper" in mid_lower
                        or "dall-e" in mid_lower
                        or "moderation" in mid_lower
                    ):
                        continue

                    models.append(
                        {
                            "id": mid,
                            "name": mid,
                            "description": f"{provider.capitalize()} model: {mid}",
                            "supports_vision": "vision" in mid_lower or "4o" in mid_lower or "vl" in mid_lower,
                            "supports_thinking": "r1" in mid_lower or "o1" in mid_lower or "o3" in mid_lower or "reason" in mid_lower,
                        }
                    )
                # Sort chat models first
                models.sort(
                    key=lambda m: (
                        "gpt-4" in m["id"]
                        or "llama-3" in m["id"]
                        or "deepseek" in m["id"]
                        or "mistral" in m["id"],
                        m["id"],
                    ),
                    reverse=True,
                )
                if models:
                    return models
            else:
                last_error = f"HTTP {resp.status_code}: {resp.text[:120]}"
        except HTTPException:
            raise
        except Exception as e:
            last_error = str(e)

    raise HTTPException(
        status_code=502,
        detail=f"Không thể truy vấn danh sách models từ {host} ({last_error or 'Không có dữ liệu'}).",
    )


def build_user_langchain_model(
    provider: str,
    model: str,
    api_key: Optional[str] = None,
    host: Optional[str] = None,
    temperature: float = 0.7,
):
    """Instantiate the corresponding LangChain Chat Model for a user."""
    from llm_utils_llm import LLMFactory

    cfg = {
        "provider": provider,
        "model": model,
        "api_key": api_key,
        "host": host,
        "temperature": temperature,
    }
    return LLMFactory.create_llm(cfg)


def get_user_llm_config(user_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve the personal LLM settings for a specific user."""
    from app.services.auth_service import is_db_online, _MEMORY_USERS

    clean_id = (user_id or "").strip()
    if not clean_id:
        return None

    if is_db_online():
        try:
            from app.database import SessionLocal
            from app.models import User

            with SessionLocal() as db:
                user = db.query(User).filter(User.id == clean_id).first()
                if user and user.llm_provider and user.llm_model:
                    return {
                        "provider": user.llm_provider,
                        "host": user.llm_host or SUPPORTED_PROVIDERS.get(user.llm_provider, {}).get("default_host", ""),
                        "api_key": user.llm_api_key or "",
                        "model": user.llm_model,
                        "models_cache": user.llm_models_cache or [],
                        "configs": user.llm_configs or {},
                    }
        except Exception as e:
            logger.warning(f"Error fetching user LLM config from DB for {clean_id}: {e}")

    # Fallback in-memory
    mem_u = _MEMORY_USERS.get(clean_id)
    if mem_u and mem_u.get("llm_provider") and mem_u.get("llm_model"):
        return {
            "provider": mem_u["llm_provider"],
            "host": mem_u.get("llm_host") or SUPPORTED_PROVIDERS.get(mem_u["llm_provider"], {}).get("default_host", ""),
            "api_key": mem_u.get("llm_api_key") or "",
            "model": mem_u["llm_model"],
            "models_cache": mem_u.get("llm_models_cache") or [],
            "configs": mem_u.get("llm_configs") or {},
        }

    return None


def save_user_llm_config(
    user_id: str,
    provider: str,
    host: Optional[str],
    api_key: Optional[str],
    model: str,
    models_cache: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Save or update user's personal LLM settings in PostgreSQL and memory."""
    from app.services.auth_service import is_db_online, _MEMORY_USERS
    from app.agent.llm import clear_user_llm_cache

    clean_id = (user_id or "").strip()
    clean_p = (provider or "").strip().lower()
    if clean_p not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=400, detail=f"Provider '{provider}' không được hỗ trợ.")

    meta = SUPPORTED_PROVIDERS[clean_p]
    clean_host = (host or "").strip() or meta["default_host"]
    clean_model = (model or "").strip()
    if not clean_model:
        raise HTTPException(status_code=400, detail="Vui lòng chọn một model từ danh sách lấy về từ Provider.")

    clean_key = (api_key or "").strip() if api_key is not None else None

    if is_db_online():
        from app.database import SessionLocal
        from app.models import User

        with SessionLocal() as db:
            user = db.query(User).filter(User.id == clean_id).first()
            if not user:
                raise HTTPException(status_code=404, detail="Người dùng không tồn tại.")

            # If api_key was not sent in update, keep existing key for this provider
            current_configs = dict(user.llm_configs or {})
            provider_saved = current_configs.get(clean_p, {})

            effective_key = clean_key if clean_key is not None else (user.llm_api_key or provider_saved.get("api_key", ""))
            if meta["requires_api_key"] and not effective_key:
                raise HTTPException(status_code=400, detail=f"Vui lòng nhập API Key cho {meta['name']}.")

            # Update provider map memory
            provider_saved["host"] = clean_host
            provider_saved["api_key"] = effective_key
            provider_saved["model"] = clean_model
            if models_cache:
                provider_saved["models"] = models_cache
            current_configs[clean_p] = provider_saved

            user.llm_provider = clean_p
            user.llm_host = clean_host
            user.llm_api_key = effective_key
            user.llm_model = clean_model
            if models_cache is not None:
                user.llm_models_cache = models_cache
            user.llm_configs = current_configs
            db.commit()

    # Update memory
    if clean_id in _MEMORY_USERS:
        u_mem = _MEMORY_USERS[clean_id]
        cur_configs = dict(u_mem.get("llm_configs") or {})
        prov_saved = cur_configs.get(clean_p, {})
        eff_key = clean_key if clean_key is not None else (u_mem.get("llm_api_key") or prov_saved.get("api_key", ""))

        prov_saved["host"] = clean_host
        prov_saved["api_key"] = eff_key
        prov_saved["model"] = clean_model
        if models_cache:
            prov_saved["models"] = models_cache
        cur_configs[clean_p] = prov_saved

        u_mem["llm_provider"] = clean_p
        u_mem["llm_host"] = clean_host
        u_mem["llm_api_key"] = eff_key
        u_mem["llm_model"] = clean_model
        if models_cache is not None:
            u_mem["llm_models_cache"] = models_cache
        u_mem["llm_configs"] = cur_configs

    clear_user_llm_cache(clean_id)

    return {
        "success": True,
        "provider": clean_p,
        "host": clean_host,
        "model": clean_model,
        "api_key_masked": mask_api_key(clean_key or ""),
        "has_api_key": bool(clean_key),
    }


def clear_user_llm_config(user_id: str) -> None:
    """Clear personal LLM settings for a user."""
    from app.services.auth_service import is_db_online, _MEMORY_USERS
    from app.agent.llm import clear_user_llm_cache

    clean_id = (user_id or "").strip()
    if is_db_online():
        from app.database import SessionLocal
        from app.models import User

        with SessionLocal() as db:
            user = db.query(User).filter(User.id == clean_id).first()
            if user:
                user.llm_provider = None
                user.llm_host = None
                user.llm_api_key = None
                user.llm_model = None
                user.llm_models_cache = []
                db.commit()

    if clean_id in _MEMORY_USERS:
        u_mem = _MEMORY_USERS[clean_id]
        u_mem["llm_provider"] = None
        u_mem["llm_host"] = None
        u_mem["llm_api_key"] = None
        u_mem["llm_model"] = None
        u_mem["llm_models_cache"] = []

    clear_user_llm_cache(clean_id)
