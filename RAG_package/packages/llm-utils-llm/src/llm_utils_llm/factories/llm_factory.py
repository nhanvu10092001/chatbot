"""Factory for creating LLM instances based on provider configuration across the LangChain ecosystem."""
import os
from typing import Any, Dict

from langchain_core.language_models import BaseLanguageModel

from llm_utils_llm.logger import logger


class LLMFactory:
    """Factory for creating LLM instances based on provider configuration across the LangChain ecosystem."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, factory_func):
        """Register a new LLM provider factory function."""
        logger.info(f"Registering LLM provider: {name}")
        cls._providers[name.lower()] = factory_func
        logger.info(f"Successfully registered LLM provider: {name}")

    @classmethod
    def create_llm(cls, config: Dict[str, Any]) -> BaseLanguageModel:
        """Create LLM instance based on configuration.

        Args:
            config: LLM configuration containing provider, model, api_key, host/base_url, temperature, etc.

        Returns:
            BaseLanguageModel: Configured LangChain Chat/LLM instance
        """
        provider = config.get("provider", "openai").lower()
        logger.info(f"Creating LLM instance with provider: {provider}")

        if provider not in cls._providers:
            cls._try_register_common_providers()

        if provider in cls._providers:
            logger.info(f"Successfully creating LLM instance for provider: {provider}")
            return cls._providers[provider](config)
        else:
            logger.error(f"Unsupported LLM provider: {provider}")
            raise ValueError(f"Unsupported LLM provider: {provider}")

    @classmethod
    def _try_register_common_providers(cls):
        """Register all supported LangChain ecosystem providers."""

        # 1. OpenAI
        try:
            from langchain_openai import ChatOpenAI

            def create_openai(config):
                cfg = config.get("openai", {}) if "openai" in config else config
                model = cfg.get("model") or config.get("model", "gpt-4o-mini")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("openai_api_key") or config.get("api_key")
                base_url = cfg.get("base_url") or cfg.get("openai_api_base") or config.get("host")
                thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))
                max_tokens = int(cfg.get("max_tokens") or config.get("max_tokens") or 1_000_000)

                kwargs: Dict[str, Any] = {
                    "model": model,
                    "api_key": api_key or None,
                    "base_url": base_url or None,
                    "max_tokens": max_tokens,
                }
                is_reasoning_model = any(k in model.lower() for k in ("o1", "o3", "reason"))
                if is_reasoning_model:
                    kwargs["reasoning_effort"] = "medium" if thinking_mode else "low"
                else:
                    kwargs["temperature"] = temp
                return ChatOpenAI(**kwargs)

            cls.register_provider("openai", create_openai)
        except ImportError:
            pass

        # 2. Anthropic / Claude
        try:
            from langchain_anthropic import ChatAnthropic

            def create_claude(config):
                cfg = config.get("claude", {}) if "claude" in config else config
                model = cfg.get("model") or config.get("model", "claude-3-5-sonnet-20241022")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                max_tokens = int(cfg.get("max_tokens", config.get("max_tokens", 4096)))
                api_key = cfg.get("api_key") or cfg.get("anthropic_api_key") or config.get("api_key")
                base_url = cfg.get("base_url") or cfg.get("anthropic_api_url") or config.get("host")
                thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))

                kwargs: Dict[str, Any] = {
                    "model": model,
                    "anthropic_api_key": api_key or None,
                    "anthropic_api_url": base_url or None,
                }
                if thinking_mode:
                    budget = int(cfg.get("thinking_budget", 2048))
                    kwargs["thinking"] = {"type": "enabled", "budget_tokens": budget}
                    kwargs["max_tokens"] = max(max_tokens, budget + 2048)
                    kwargs["temperature"] = 1.0  # Anthropic requires temperature=1.0 with thinking
                else:
                    kwargs["max_tokens"] = max_tokens
                    kwargs["temperature"] = temp
                return ChatAnthropic(**kwargs)

            cls.register_provider("claude", create_claude)
            cls.register_provider("anthropic", create_claude)
        except ImportError:
            pass

        # 3. Google Gemini
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            def create_gemini(config):
                cfg = config.get("google_genai", {}) if "google_genai" in config else config
                model = cfg.get("model") or config.get("model", "gemini-1.5-flash")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("google_api_key") or config.get("api_key")
                thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))

                kwargs: Dict[str, Any] = {
                    "model": model,
                    "google_api_key": api_key or None,
                    "temperature": temp,
                }
                # Directly disable or enable thinking on Gemini 2.0+ models via LangChain param
                if not thinking_mode:
                    kwargs["thinking_budget"] = 0
                else:
                    kwargs["thinking_budget"] = int(cfg.get("thinking_budget", 2048))

                return ChatGoogleGenerativeAI(**kwargs)

            cls.register_provider("google_genai", create_gemini)
            cls.register_provider("gemini", create_gemini)
            cls.register_provider("google", create_gemini)
        except ImportError:
            pass

        # 4. Groq
        try:
            from langchain_groq import ChatGroq

            def create_groq(config):
                cfg = config.get("groq", {}) if "groq" in config else config
                model = cfg.get("model") or config.get("model", "llama-3.3-70b-versatile")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("groq_api_key") or config.get("api_key")
                thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))

                kwargs: Dict[str, Any] = {
                    "model": model,
                    "api_key": api_key or None,
                    "temperature": temp,
                }
                if any(k in model.lower() for k in ("r1", "reason")):
                    kwargs["reasoning_format"] = "raw" if thinking_mode else "hidden"
                return ChatGroq(**kwargs)

            cls.register_provider("groq", create_groq)
        except ImportError:
            try:
                from langchain_openai import ChatOpenAI

                def create_groq_fallback(config):
                    cfg = config.get("groq", {}) if "groq" in config else config
                    model = cfg.get("model") or config.get("model", "llama-3.3-70b-versatile")
                    temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                    api_key = cfg.get("api_key") or cfg.get("groq_api_key") or config.get("api_key")
                    thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))
                    kwargs: Dict[str, Any] = {
                        "model": model,
                        "temperature": temp,
                        "api_key": api_key or None,
                        "base_url": "https://api.groq.com/openai/v1",
                    }
                    if any(k in model.lower() for k in ("r1", "reason")) and not thinking_mode:
                        kwargs["extra_body"] = {"reasoning_format": "hidden"}
                    return ChatOpenAI(**kwargs)

                cls.register_provider("groq", create_groq_fallback)
            except ImportError:
                pass

        # 5. Mistral AI
        try:
            from langchain_mistralai import ChatMistralAI

            def create_mistral(config):
                cfg = config.get("mistral", {}) if "mistral" in config else config
                model = cfg.get("model") or config.get("model", "mistral-large-latest")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("mistral_api_key") or config.get("api_key")
                endpoint = cfg.get("host") or cfg.get("base_url") or config.get("host")
                return ChatMistralAI(
                    model=model,
                    api_key=api_key or None,
                    endpoint=endpoint or None,
                    temperature=temp,
                )

            cls.register_provider("mistral", create_mistral)
            cls.register_provider("mistralai", create_mistral)
        except ImportError:
            pass

        # 6. Ollama
        try:
            from langchain_ollama import ChatOllama

            def create_ollama(config):
                cfg = config.get("ollama", {}) if "ollama" in config else config
                model = cfg.get("model") or config.get("model", "llama3.2")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                base_url = cfg.get("host") or cfg.get("base_url") or config.get("host") or "http://localhost:11434"
                thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))
                return ChatOllama(
                    model=model,
                    base_url=base_url,
                    temperature=temp,
                    reasoning=thinking_mode,
                )

            cls.register_provider("ollama", create_ollama)
        except ImportError:
            try:
                from langchain_openai import ChatOpenAI

                def create_ollama_fallback(config):
                    cfg = config.get("ollama", {}) if "ollama" in config else config
                    model = cfg.get("model") or config.get("model", "llama3.2")
                    temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                    base_url = (cfg.get("host") or cfg.get("base_url") or config.get("host") or "http://localhost:11434").rstrip("/")
                    endpoint = f"{base_url}/v1" if not base_url.endswith("/v1") else base_url
                    thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))
                    kwargs: Dict[str, Any] = {
                        "model": model,
                        "temperature": temp,
                        "api_key": "ollama",
                        "base_url": endpoint,
                    }
                    if not thinking_mode:
                        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
                    return ChatOpenAI(**kwargs)

                cls.register_provider("ollama", create_ollama_fallback)
            except ImportError:
                pass

        # 7. DeepSeek
        try:
            from langchain_openai import ChatOpenAI

            def create_deepseek(config):
                cfg = config.get("deepseek", {}) if "deepseek" in config else config
                model = cfg.get("model") or config.get("model", "deepseek-chat")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("deepseek_api_key") or config.get("api_key")
                base_url = cfg.get("host") or cfg.get("base_url") or config.get("host") or "https://api.deepseek.com"
                thinking_mode = bool(cfg.get("thinking_mode", config.get("thinking_mode", False)))
                kwargs: Dict[str, Any] = {
                    "model": model,
                    "temperature": temp,
                    "api_key": api_key or None,
                    "base_url": base_url,
                }
                # If reasoner model or thinking explicitly configured
                if "reason" in model.lower() or "r1" in model.lower():
                    kwargs["extra_body"] = {"thinking": {"type": "enabled" if thinking_mode else "disabled"}}
                return ChatOpenAI(**kwargs)

            cls.register_provider("deepseek", create_deepseek)
        except ImportError:
            pass

        # 8. OpenRouter
        try:
            from langchain_openai import ChatOpenAI

            def create_openrouter(config):
                cfg = config.get("openrouter", {}) if "openrouter" in config else config
                model = cfg.get("model") or config.get("model", "openai/gpt-4o-mini")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("openrouter_api_key") or config.get("api_key")
                base_url = cfg.get("host") or cfg.get("base_url") or config.get("host") or "https://openrouter.ai/api/v1"
                return ChatOpenAI(
                    model=model,
                    temperature=temp,
                    api_key=api_key or None,
                    base_url=base_url,
                )

            cls.register_provider("openrouter", create_openrouter)
        except ImportError:
            pass

        # 9. Together AI
        try:
            from langchain_openai import ChatOpenAI

            def create_together(config):
                cfg = config.get("together", {}) if "together" in config else config
                model = cfg.get("model") or config.get("model", "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or cfg.get("together_api_key") or config.get("api_key")
                base_url = cfg.get("host") or cfg.get("base_url") or config.get("host") or "https://api.together.xyz/v1"
                return ChatOpenAI(
                    model=model,
                    temperature=temp,
                    api_key=api_key or None,
                    base_url=base_url,
                )

            cls.register_provider("together", create_together)
        except ImportError:
            pass

        # 10. Custom OpenAI-Compatible
        try:
            from langchain_openai import ChatOpenAI

            def create_custom_openai(config):
                cfg = config.get("custom_openai", {}) if "custom_openai" in config else config
                model = cfg.get("model") or config.get("model", "default")
                temp = float(cfg.get("temperature", config.get("temperature", 0.7)))
                api_key = cfg.get("api_key") or config.get("api_key") or "not-needed"
                base_url = cfg.get("host") or cfg.get("base_url") or config.get("host") or "http://localhost:8000/v1"
                max_tokens = int(cfg.get("max_tokens") or config.get("max_tokens") or 1_000_000)
                return ChatOpenAI(
                    model=model,
                    temperature=temp,
                    api_key=api_key,
                    base_url=base_url,
                    max_tokens=max_tokens,
                )

            cls.register_provider("custom_openai", create_custom_openai)
            cls.register_provider("custom", create_custom_openai)
        except ImportError:
            pass
