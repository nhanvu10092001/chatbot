"""CLI Chat — Interactive terminal chatbot using agent_tool_packages.

Run:
    cd src/demos/agent_chatbot_demo
    python cli_chat.py

Commands:
    /quit, /exit   — Exit the chatbot
    /tools         — List all registered tools
    /clear         — Clear conversation history
    /help          — Show help
"""

import asyncio
import os
import sys

from dotenv import load_dotenv

# Load .env from current directory or project root
for env_path in [".env", os.path.join(os.path.dirname(__file__), ".env")]:
    if os.path.exists(env_path):
        load_dotenv(env_path)
        break

from chatbot import create_agent, chat, chat_stream
from agent_tools import ServiceToolRegistry


BANNER = """
╔══════════════════════════════════════════════════════════╗
║              🤖   Agent Chatbot  🤖               ║
║──────────────────────────────────────────────────────────║
║  Chat naturally, and I'll use tools when needed!         ║
║                                                          ║
║  Commands:                                               ║
║    /tools  — List available tools                        ║
║    /clear  — Reset conversation                          ║
║    /quit   — Exit                                        ║
╚══════════════════════════════════════════════════════════╝
"""


async def main():
    print(BANNER)

    # Check for API key
    if not os.getenv("OPENAI_API_KEY"):
        print("❌ OPENAI_API_KEY not set!")
        print("   Create a .env file from .env.example and set your key.")
        print("   Or: export OPENAI_API_KEY=sk-...")
        return

    # Optional: MCP server
    mcp_url = os.getenv("MCP_SERVER_URL")

    # Create agent
    agent = await create_agent(mcp_server_url=mcp_url)

    # Conversation config with thread_id for memory
    config = {"configurable": {"thread_id": "cli-session-1"}}

    # Chat loop
    while True:
        try:
            user_input = input("\n👤 You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\n👋 Goodbye!")
            break

        if not user_input:
            continue

        # Handle commands
        if user_input.startswith("/"):
            cmd = user_input.lower()
            if cmd in ("/quit", "/exit", "/q"):
                print("👋 Goodbye!")
                break
            elif cmd == "/tools":
                tools_info = ServiceToolRegistry.list_tools()
                print(f"\n📦 {len(tools_info)} registered tools:")
                for t in tools_info:
                    print(f"   • {t['name']}: {t['description'][:70]}")
                continue
            elif cmd == "/clear":
                config["configurable"]["thread_id"] = f"cli-session-{id(object())}"
                print("🔄 Conversation cleared.")
                continue
            elif cmd == "/help":
                print(BANNER)
                continue
            else:
                print(f"❓ Unknown command: {cmd}. Type /help for help.")
                continue

        # Chat with agent (streaming)
        print("\n🤖 Assistant: ", end="", flush=True)
        try:
            full_response = ""
            async for chunk in chat_stream(agent, user_input, config):
                print(chunk, end="", flush=True)
                full_response += chunk
            if not full_response:
                # Fallback to non-streaming if stream yields nothing
                response = await chat(agent, user_input, config)
                print(response, end="")
            print()  # newline after response
        except Exception as e:
            print(f"\n❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(main())
