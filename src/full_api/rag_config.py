"""
RAG configuration loader for .
Mirrors benchmark_be/app/llm_plugin_const.py, adapted to 's env vars.
"""

import os
import yaml
from dotenv import load_dotenv

load_dotenv()

RAG_CONFIG_PATH = os.getenv("RAG_CONFIG")


def load_rag_config() -> dict:
    """Load RAG configuration from YAML file (RAG_CONFIG env var) or fall back to defaults."""

    with open(RAG_CONFIG_PATH, "r") as f:
        config = yaml.safe_load(f)
    print(f"✓ Loaded RAG config from {RAG_CONFIG_PATH}")
    return config



llm_utils_rag_config = load_rag_config()
