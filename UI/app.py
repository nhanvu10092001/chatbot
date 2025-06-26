import gradio as gr
import requests
import uuid

# Generate a unique session ID for each user
def get_session_id():
    return str(uuid.uuid4())

session_id = get_session_id()

def chat_interface(message, history):
    # Replace with your FastAPI endpoint URL
    api_url = "http://localhost:11000/chat"  # Assuming your FastAPI is running on port 11000

    payload = {
        "input": message,
        "session_id": session_id
    }

    try:
        response = requests.post(api_url, json=payload)
        response.raise_for_status()  # Raise an exception for HTTP errors (4xx or 5xx)
        agent_response = response.json().get("response", "No response from agent.")
        return agent_response
    except requests.exceptions.RequestException as e:
        return f"Error connecting to agent: {e}"

if __name__ == "__main__":
    demo = gr.ChatInterface(
        fn=chat_interface,
        chatbot=gr.Chatbot(),
        textbox=gr.Textbox(placeholder="Type your message here...", container=False, scale=7),
        title="Chat with Agent (Gradio)",
        description="Type your message and press Enter to chat with the agent.",
        theme="soft",
        examples=["Hello", "What can you do?", "Tell me a joke"],
        cache_examples=True
    )

    demo.launch(share=False)
