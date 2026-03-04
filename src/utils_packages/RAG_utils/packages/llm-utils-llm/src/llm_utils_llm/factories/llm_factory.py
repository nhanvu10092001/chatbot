"""Factory for creating LLM instances based on provider configuration."""
import os
from typing import Any, Dict

from langchain_core.language_models import BaseLLM

from llm_utils_llm.logger import logger


class LLMFactory:
    """Factory for creating LLM instances based on provider configuration."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, factory_func):
        """Register a new LLM provider factory function."""
        logger.info(f"Registering LLM provider: {name}")
        cls._providers[name.lower()] = factory_func
        logger.info(f"Successfully registered LLM provider: {name}")

    @classmethod
    def create_llm(cls, config: Dict[str, Any]) -> BaseLLM:
        """Create LLM instance based on configuration.

        Args:
            config: LLM configuration containing provider and settings

        Returns:
            BaseLLM: Configured LLM instance

        Raises:
            ValueError: If provider is not supported
        """
        provider = config.get("provider", "openai").lower()
        logger.info(f"Creating LLM instance with provider: {provider}")

        if provider not in cls._providers:
            logger.info(f"Provider {provider} not registered, trying to register common providers")
            # Try to import common providers
            cls._try_register_common_providers()

        if provider in cls._providers:
            logger.info(f"Successfully creating LLM instance for provider: {provider}")
            return cls._providers[provider](config)
        else:
            logger.error(f"Unsupported LLM provider: {provider}")
            raise ValueError(f"Unsupported LLM provider: {provider}")

    @classmethod
    def _try_register_common_providers(cls):
        """Try to register common providers if available."""
        # Try Ollama
        try:
            from langchain_ollama import OllamaLLM

            def create_ollama(config):
                ollama_config = config.get("ollama", {})
                return OllamaLLM(
                    model=ollama_config.get("model", "llama2"),
                    base_url=ollama_config.get("base_url", "http://localhost:11434"),
                    temperature=ollama_config.get("temperature", 0.7),
                )

            cls.register_provider("ollama", create_ollama)
        except ImportError:
            pass

        # Try OpenAI
        try:
            from langchain_openai import ChatOpenAI

            def create_openai(config):
                openai_config = config.get("openai", {})
                return ChatOpenAI(
                    model=openai_config.get("model", "gpt-3.5-turbo-instruct"),
                    temperature=openai_config.get("temperature", 0.7),
                    api_key=openai_config.get("openai_api_key", os.getenv("OPENAI_API_KEY")),
                )

            cls.register_provider("openai", create_openai)
        except ImportError:
            pass
