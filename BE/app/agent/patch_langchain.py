"""Monkey-patches for LangChain provider integrations to preserve reasoning/thinking tokens.

Standard LangChain ChatOpenAI discards unknown keys in `choice.delta` (e.g. `reasoning_content`, `reasoning`).
This module patches `_convert_delta_to_message_chunk` and `_convert_dict_to_message` across LangChain
providers so that reasoning and thinking tokens are captured into `AIMessageChunk.additional_kwargs["reasoning_content"]`.
"""

from __future__ import annotations

import logging
from typing import Any, Mapping

logger = logging.getLogger(__name__)

_PATCHED = False


def apply_langchain_patches() -> None:
    """Apply runtime monkey-patches to LangChain chat models."""
    global _PATCHED
    if _PATCHED:
        return

    _patch_langchain_openai()
    _patch_langchain_groq()
    _PATCHED = True
    logger.info("LangChain reasoning token preservation patches applied successfully.")


def _patch_langchain_openai() -> None:
    """Patch langchain_openai to preserve reasoning_content / reasoning."""
    try:
        from langchain_openai.chat_models import base as openai_base
        from langchain_core.messages import AIMessageChunk, AIMessage

        # 1. Patch streaming chunk converter
        orig_delta_converter = getattr(openai_base, "_convert_delta_to_message_chunk", None)
        if orig_delta_converter and not getattr(orig_delta_converter, "_is_reasoning_patched", False):

            def patched_convert_delta_to_message_chunk(
                _dict: Mapping[str, Any], default_class: type
            ) -> Any:
                chunk = orig_delta_converter(_dict, default_class)
                if isinstance(chunk, AIMessageChunk) and isinstance(_dict, dict):
                    for k in ("reasoning_content", "reasoning", "thinking", "thought"):
                        val = _dict.get(k)
                        if val and isinstance(val, str):
                            chunk.additional_kwargs[k] = val
                            if "reasoning_content" not in chunk.additional_kwargs:
                                chunk.additional_kwargs["reasoning_content"] = val
                return chunk

            patched_convert_delta_to_message_chunk._is_reasoning_patched = True
            openai_base._convert_delta_to_message_chunk = patched_convert_delta_to_message_chunk
            logger.debug("Patched langchain_openai._convert_delta_to_message_chunk")

        # 2. Patch full completion converter
        orig_dict_converter = getattr(openai_base, "_convert_dict_to_message", None)
        if orig_dict_converter and not getattr(orig_dict_converter, "_is_reasoning_patched", False):

            def patched_convert_dict_to_message(_dict: Mapping[str, Any]) -> Any:
                msg = orig_dict_converter(_dict)
                if isinstance(msg, AIMessage) and isinstance(_dict, dict):
                    for k in ("reasoning_content", "reasoning", "thinking", "thought"):
                        val = _dict.get(k)
                        if val and isinstance(val, str):
                            msg.additional_kwargs[k] = val
                            if "reasoning_content" not in msg.additional_kwargs:
                                msg.additional_kwargs["reasoning_content"] = val
                return msg

            patched_convert_dict_to_message._is_reasoning_patched = True
            openai_base._convert_dict_to_message = patched_convert_dict_to_message
            logger.debug("Patched langchain_openai._convert_dict_to_message")

    except ImportError:
        logger.debug("langchain_openai not installed, skipping patch.")
    except Exception as e:
        logger.warning(f"Failed to patch langchain_openai: {e}")


def _patch_langchain_groq() -> None:
    """Patch langchain_groq to ensure reasoning_content / reasoning are always set."""
    try:
        from langchain_groq import chat_models as groq_models
        from langchain_core.messages import AIMessageChunk

        orig_groq_converter = getattr(groq_models, "_convert_chunk_to_message_chunk", None)
        if orig_groq_converter and not getattr(orig_groq_converter, "_is_reasoning_patched", False):

            def patched_convert_chunk_to_message_chunk(chunk: Mapping[str, Any], default_class: type) -> Any:
                msg_chunk = orig_groq_converter(chunk, default_class)
                if isinstance(msg_chunk, AIMessageChunk) and isinstance(chunk, dict):
                    choices = chunk.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        delta = choices[0].get("delta") or {}
                        if isinstance(delta, dict):
                            for k in ("reasoning_content", "reasoning", "thinking", "thought"):
                                val = delta.get(k)
                                if val and isinstance(val, str):
                                    msg_chunk.additional_kwargs[k] = val
                                    if "reasoning_content" not in msg_chunk.additional_kwargs:
                                        msg_chunk.additional_kwargs["reasoning_content"] = val
                return msg_chunk

            patched_convert_chunk_to_message_chunk._is_reasoning_patched = True
            groq_models._convert_chunk_to_message_chunk = patched_convert_chunk_to_message_chunk
            logger.debug("Patched langchain_groq._convert_chunk_to_message_chunk")

    except ImportError:
        logger.debug("langchain_groq not installed, skipping patch.")
    except Exception as e:
        logger.warning(f"Failed to patch langchain_groq: {e}")


# Auto-apply on import
apply_langchain_patches()
