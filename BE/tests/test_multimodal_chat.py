"""Unit tests for multimodal image chat: direct LLM multimodal input, attachment context, and fallback."""

import io
import pytest
from PIL import Image
from langchain_core.messages import HumanMessage, AIMessage

from app.agent.security import check_prompt_injection
from app.services.chat_stream_service import (
    _build_attachment_context,
    _optimize_image_for_llm,
    _prepare_multimodal_image_blocks,
    _strip_image_blocks_from_messages,
)


def test_optimize_image_downscaling():
    # Create large 3000x2000 image
    img = Image.new("RGB", (3000, 2000), color="blue")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    raw_bytes = buf.getvalue()

    b64_data, eff_mime = _optimize_image_for_llm(raw_bytes, mime_type="image/jpeg", max_dim=1500)
    assert eff_mime == "image/jpeg"
    assert len(b64_data) > 0

    # Verify downscaled dimensions
    import base64
    dec_bytes = base64.b64decode(b64_data)
    with Image.open(io.BytesIO(dec_bytes)) as opt_img:
        w, h = opt_img.size
        assert max(w, h) <= 1500
        assert w == 1500 or h == 1500


def test_build_attachment_context_with_and_without_direct_images():
    att = [
        {
            "file_id": "01940000-0000-7000-8000-000000000001",
            "minio_key": "chat-temp/test_image.png",
            "filename": "chart.png",
            "file_type": "image",
            "mime_type": "image/png",
        }
    ]
    # Without direct images
    ctx_indirect = _build_attachment_context(att, has_direct_images=False)
    assert "inspect_image" in ctx_indirect
    assert "chart.png" in ctx_indirect
    assert "directly embedded in your visual input" not in ctx_indirect

    # With direct images
    ctx_direct = _build_attachment_context(att, has_direct_images=True)
    assert "directly embedded in your visual input" in ctx_direct
    assert "inspect_image" in ctx_direct


def test_strip_image_blocks_from_messages():
    raw_msgs = [
        HumanMessage(
            content=[
                {"type": "text", "text": "Analyze this chart"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,12345"}},
            ]
        ),
        AIMessage(content="Analysis result"),
    ]
    stripped = _strip_image_blocks_from_messages(raw_msgs)
    assert len(stripped) == 2
    assert isinstance(stripped[0], HumanMessage)
    assert isinstance(stripped[0].content, str)
    assert "Analyze this chart" in stripped[0].content
    assert "12345" not in stripped[0].content
    assert stripped[1].content == "Analysis result"


@pytest.mark.asyncio
async def test_security_guardrail_with_multimodal_message():
    class FakeLLM:
        def with_structured_output(self, schema, **kwargs):
            return self

        async def ainvoke(self, prompt, **kwargs):
            from app.agent.security import SecurityGuardResult
            return SecurityGuardResult(is_safe=True, reasoning="Clean multimodal user input")

    fake_llm = FakeLLM()
    state = {
        "messages": [
            HumanMessage(
                content=[
                    {"type": "text", "text": "Can you describe what is shown here?"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,ABCDEF"}},
                ]
            )
        ]
    }
    res = await check_prompt_injection(state, llm=fake_llm)
    assert res.get("is_safe") is True
