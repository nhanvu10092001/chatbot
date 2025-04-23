import gradio as gr
import requests

def get_agent_response(user_message, chat_history):
    # Replace with the actual API endpoint URL
    api_url = "http://0.0.0.0:8800/chat"  # Example URL
    try:
        response = requests.post(api_url, json={"message": user_message})
        response.raise_for_status()  # Raise HTTPError for bad responses (4xx or 5xx)
        agent_response = response.json()["output_message"]  # Assuming the API returns a JSON with a "response" key
        chat_history.append((user_message, agent_response))
        return "", chat_history
    except requests.exceptions.RequestException as e:
        return f"Error: Could not connect to the API. {e}", chat_history
    except (KeyError, ValueError) as e:
        return f"Error: Invalid API response. {e}", chat_history

with gr.Blocks() as iface:
    chatbot = gr.Chatbot()
    msg = gr.Textbox()
    clear = gr.Button("Clear")

    msg.submit(get_agent_response, [msg, chatbot], [msg, chatbot])
    clear.click(lambda: None, None, chatbot, queue=False)

iface.launch()
