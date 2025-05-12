import uuid

import gradio as gr
import requests


def chat_interface(messages, history, session_id):
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]

    user_input = messages[-1]["content"]  # Extract the latest user message
    bot_reply = ""

    with requests.post(
        "http://127.0.0.1:8001/chat_with_agent",
        json={"message": user_input, "session_id": session_id},
        stream=True,
    ) as response:
        for chunk in response.iter_content(chunk_size=1024):
            if chunk:
                bot_reply += chunk.decode()
                yield [{"role": "assistant", "content": bot_reply}]
    # return [{"role": "assistant", "content": bot_reply}]


if __name__ == "__main__":
    with gr.Blocks() as demo:
        session_id = gr.Textbox(label="Session ID", placeholder="Enter session ID")

        chat = gr.ChatInterface(
            fn=chat_interface,
            additional_inputs=[session_id],
            type="messages",
        )

    demo.launch(server_name="0.0.0.0")
