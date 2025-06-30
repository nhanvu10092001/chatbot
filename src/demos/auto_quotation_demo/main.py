import uuid

import gradio as gr
import requests


def generate_session_id():
    return str(uuid.uuid4())


def chat_interface(messages, history, session_id):
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]

    user_input = messages[-1]["content"]  # Lấy tin nhắn người dùng mới nhất
    bot_reply = ""
    with requests.post(
        "http://0.0.0.0:8000/chat_with_agent",
        json={"message": user_input, "session_id": session_id},
        timeout=100,  # Thêm timeout để tránh treo nếu server không phản hồi
    ) as response:
        for chunk in response.iter_content(chunk_size=1024):
            if chunk:
                bot_reply += chunk.decode()
                yield [{"role": "assistant", "content": bot_reply}]


if __name__ == "__main__":
    with gr.Blocks() as demo:
        session_id_state = gr.State(generate_session_id())
        session_id_display = gr.Textbox(
            label="Session ID", value=session_id_state.value, interactive=False
        )
        session_id_display.value = session_id_state.value
        regenerate_button = gr.Button("Tạo Session ID mới")
        chat = gr.ChatInterface(
            fn=chat_interface,
            additional_inputs=[session_id_state],
            type="messages",
        )

        def regenerate_session_id():
            new_id = generate_session_id()
            return new_id, new_id

        regenerate_button.click(
            fn=regenerate_session_id,
            inputs=[],
            outputs=[session_id_state, session_id_display],
        )
    demo.launch(server_name="0.0.0.0")
