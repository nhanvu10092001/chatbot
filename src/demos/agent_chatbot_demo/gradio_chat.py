"""Gradio Chat UI — Web-based chatbot using agent_tool_packages.

Run:
    cd src/demos/agent_chatbot_demo
    python gradio_chat.py

Then open http://localhost:7860 in your browser.
"""

import asyncio
import os
import sys
import tempfile
from uuid import uuid4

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


def upload_image_to_s3(filepath: str) -> dict:
    """Upload a local file to MinIO/S3 and return image_id + s3_path.
    
    Also registers the image in MongoDB so consumers can find it.
    """
    from agent_tools.core.clients import get_s3_client, get_s3_bucket, get_mongo_collection

    s3 = get_s3_client()
    bucket = get_s3_bucket()
    image_id = str(uuid4())
    s3_root = os.getenv("S3_FILE_ROOT_PATH", "img_upload")
    s3_key = f"{s3_root}/{image_id}"

    content_type = "image/jpeg"
    if filepath.lower().endswith(".png"):
        content_type = "image/png"

    s3.upload_file(
        filepath, bucket, s3_key,
        ExtraArgs={"Metadata": {"Content-Type": content_type}},
    )

    # Register in MongoDB (same as img_upload consumer does)
    db_name = os.getenv("IMG_API_DB_NAME", "image_db")
    collection_name = os.getenv("IMG_API_DB_UPLOAD_COLLECTION_NAME", "image_upload")
    collection = get_mongo_collection(db_name, collection_name)
    # Use sync insert (motor is async but we can use pymongo directly here)
    import pymongo
    mongo_url = os.getenv("MONGO_URL", "mongodb://localhost:27017/")
    sync_client = pymongo.MongoClient(mongo_url)
    sync_client[db_name][collection_name].update_one(
        {"image_id": image_id},
        {"$set": {"image_id": image_id, "s3_path": s3_key}},
        upsert=True,
    )

    return {"image_id": image_id, "s3_path": s3_key}


async def respond(message: dict, history: list):
    """Handle user message (text + optional files) and stream response."""
    agent = await get_agent()

    # Build the message text
    text_parts = []

    # If user uploaded files, upload to S3 and provide image_id + s3_path directly
    files = message.get("files", [])
    if files:
        for f in files:
            filepath = f if isinstance(f, str) else f.get("path", "")
            if filepath and os.path.isfile(filepath):
                try:
                    result = upload_image_to_s3(filepath)
                    fname = os.path.basename(filepath)
                    text_parts.append(
                        f"[Uploaded image: {fname}]\n"
                        f"Image has been uploaded to S3. Details:\n"
                        f"- image_id: {result['image_id']}\n"
                        f"- s3_path: {result['s3_path']}\n"
                        f"Use these values directly with blur_image, ocr_driver_license, "
                        f"or ocr_receipt_invoice tools. Do NOT call upload_image again."
                    )
                except Exception as e:
                    text_parts.append(f"[Failed to upload {os.path.basename(filepath)}: {e}]")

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
        # 🤖  Agent Chatbot
        Chat naturally — the agent will automatically use tools when needed.
        You can also **upload images** for blur or OCR processing!

        **Available tools:**
        `get_time` · `get_weather` · `search_web` · `search_knowledge_base`
        · `upload_image` · `blur_image` · `ocr_driver_license` · `ocr_receipt_invoice`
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
