"""Gradio Chat UI — Web-based chatbot using agent_tool_packages.

Run:
    cd src/demos/agent_chatbot_demo
    python gradio_chat.py

Then open http://localhost:7860 in your browser.
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

# Load .env
for env_path in [".env", os.path.join(os.path.dirname(__file__), ".env")]:
    if os.path.exists(env_path):
        load_dotenv(env_path)
        break

import gradio as gr
from chatbot import create_agent, chat_stream, chat

# Global agent instance
_agent = None
_config = {"configurable": {"thread_id": "gradio-session-1"}}


async def get_agent():
    """Lazy-init the agent (created once on first message)."""
    global _agent
    if _agent is None:
        mcp_url = os.getenv("MCP_SERVER_URL")
        _agent = await create_agent(mcp_server_url=mcp_url)
    return _agent


async def respond(message: dict, history: list):
    """Handle user message (text + optional files) and stream response.

    Files are NOT uploaded here — the agent's upload_image tool handles
    the entire upload flow after the Coordinator analyses user intent.
    We only pass local file paths to the agent.
    """
    agent = await get_agent()

    # Build the message text
    text_parts = []

    # If user uploaded files, pass file paths to the agent (NOT upload directly)
    files = message.get("files", [])
    if files:
        for f in files:
            filepath = f if isinstance(f, str) else f.get("path", "")
            if filepath and os.path.isfile(filepath):
                fname = os.path.basename(filepath)
                text_parts.append(
                    f"[User uploaded file: {fname}]\n"
                    f"Local file path: {filepath}\n"
                    f"Use upload_image tool with file_path=\"{filepath}\" to upload "
                    f"this image first, then process as needed."
                )

    user_text = message.get("text", "").strip()
    if user_text:
        text_parts.append(user_text)

    if not text_parts:
        yield "Please enter a message or upload an image."
        return

    full_message = "\n\n".join(text_parts)

    try:
        partial = ""
        async for chunk in chat_stream(agent, full_message, _config):
            partial += chunk
            yield partial

        # Fallback if streaming yields nothing
        if not partial:
            response = await chat(agent, full_message, _config)
            yield response
    except Exception as e:
        yield f"❌ Error: {str(e)}"


def clear_memory():
    """Reset conversation thread."""
    global _config
    _config = {"configurable": {"thread_id": f"gradio-session-{id(object())}"}}
    return None


# ── Build Gradio UI ─────────────────────────────────────────────────

with gr.Blocks(
    title=" Agent Chatbot",
    theme=gr.themes.Soft(),
) as demo:
    gr.Markdown(
        """
        # 🤖  Agent Chatbot (Multi-Agent)
        Chat naturally — the **coordinator** will automatically delegate to
        specialised subagents when needed.
        You can also **upload images** for blur or OCR processing!

        **Architecture:**
        Coordinator → `image-agent` (upload · blur · OCR) | `general-agent` (time · weather · search · KB)
        """
    )

    chatbot = gr.ChatInterface(
        fn=respond,
        type="messages",
        multimodal=True,
        fill_height=True,
        examples=[
            {"text": "Bây giờ mấy giờ rồi?"},
            {"text": "Thời tiết ở Hà Nội thế nào?"},
            {"text": "What's the latest news about AI?"},
            {"text": "Hãy blur khuôn mặt trong ảnh này"},
            {"text": "OCR giấy phép lái xe trong ảnh này"},
        ],
    )


if __name__ == "__main__":
    if not os.getenv("OPENAI_API_KEY"):
        print("❌ OPENAI_API_KEY not set!")
        print("   Create a .env file from .env.example and set your key.")
        sys.exit(1)

    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
    )
