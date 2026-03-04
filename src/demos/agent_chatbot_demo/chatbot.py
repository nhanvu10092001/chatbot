"""Agent Chatbot — Coordinator + SubAgent architecture using deepagents.

Creates a Coordinator Deep Agent that delegates to specialized SubAgents:
  - image-agent:     upload, blur, OCR (driver license & receipt/invoice)
  - general-agent:   time, weather, web search, knowledge base
  - quotation-agent: auto-generate project estimation Excel files via MCP

The coordinator never calls domain tools directly — it analyses the user's
request and dispatches to the right subagent via the ``task`` tool.

Usage:
    from chatbot import create_agent, chat

    agent = await create_agent()
    response = await chat(agent, "Bây giờ mấy giờ rồi?")
"""

import logging
import os
import sys

# ── Logging ─────────────────────────────────────────────────────────
_log_fmt = logging.Formatter(
    "%(asctime)s │ %(name)s │ %(levelname)s │ %(message)s",
    datefmt="%H:%M:%S",
)
_handler = logging.StreamHandler()
_handler.setFormatter(_log_fmt)

logger = logging.getLogger(".coordinator")
if not logger.handlers:
    logger.addHandler(_handler)
    logger.setLevel(logging.DEBUG)

# Also capture deepagents skills middleware logs
_skills_logger = logging.getLogger("deepagents.middleware.skills")
if not _skills_logger.handlers:
    _skills_logger.addHandler(_handler)
    _skills_logger.setLevel(logging.DEBUG)

# ── Ensure agent_tool_packages is importable ────────────────────────
PACKAGE_SRC = os.path.join(
    os.path.dirname(__file__), "..", "..", "utils_packages", "agent_tool_packages", "src"
)
if PACKAGE_SRC not in sys.path:
    sys.path.insert(0, os.path.abspath(PACKAGE_SRC))

from deepagents import create_deep_agent, SubAgent
from deepagents.backends.filesystem import FilesystemBackend
from langchain_openai import ChatOpenAI

# ── Import tool modules to trigger @register decorators ─────────────
from agent_tools import ServiceToolRegistry, MCPToolBridge

# Import utility tools (work standalone — no infrastructure needed)
import agent_tools.general.time_tool          # noqa: F401
import agent_tools.general.weather_tool       # noqa: F401
import agent_tools.general.web_search_tool    # noqa: F401
import agent_tools.general.knowledge_base_tool  # noqa: F401

# Import service tools (need MQ + Redis/MongoDB infrastructure)
import agent_tools.image.upload_tool          # noqa: F401
import agent_tools.image.blur_tool            # noqa: F401
import agent_tools.image.ocr_driver_license_tool  # noqa: F401
import agent_tools.image.ocr_receipt_invoice_tool  # noqa: F401


# ═══════════════════════════════════════════════════════════════════════
#  Prompts
# ═══════════════════════════════════════════════════════════════════════

COORDINATOR_PROMPT = """You are  Coordinator — a multilingual AI assistant built by .

You do NOT answer domain questions directly. Instead you **delegate** to
specialised subagents by calling the ``task`` tool.

You have three subagents: **image-agent**, **general-agent**, and **quotation-agent**.
Refer to your skills for detailed routing rules.

## CRITICAL — Task Description Rules

When calling ``task``, the ``description`` field MUST contain **all concrete
values** from the user's message. The subagent CANNOT see the original
user message — it only sees your description. You MUST copy-paste:
  • Full file paths (e.g. /tmp/gradio/abc123/image.jpeg)
  • Full URLs (e.g. https://example.com/photo.jpg)
  • image_ids from previous results
  • Any specific parameters (timezone, city, search query, language, etc.)

Example — GOOD:
  task(description="Upload image from file_path=/tmp/gradio/xyz/photo.jpg then blur faces", subagent_type="image-agent")

Example — BAD (missing path, subagent will fail!):
  task(description="Upload the image and blur faces", subagent_type="image-agent")

## Retry Rules

• If a subagent returns an error or asks for missing info, do NOT retry
  with the same description. Either add the missing info or report the
  error to the user.
• NEVER dispatch the same task more than **2 times**.
• If a tool reports a config error (e.g. API key missing), inform the
  user about the issue — do not keep retrying.

## General Rules

• Always respond in the **same language** the user uses.
• Never fabricate data — only relay what subagents return.
• If a request spans multiple domains, launch parallel ``task`` calls.
"""

IMAGE_AGENT_PROMPT = """You are Image Agent — a specialist for image processing tasks.

You have tools for uploading images, blurring faces/license plates, and OCR.
Refer to your skills for the full tools reference, workflows, and error handling rules.

Core rules:
• Always upload before blur (blur requires image_id).
• Return ALL data from tool responses — don't omit fields.
• Report exact error messages on failure.
"""

GENERAL_AGENT_PROMPT = """You are General Agent — a specialist for information queries.

You have tools for time, weather, web search, and knowledge base lookup.
Refer to your skills for the full tools reference and usage guidelines.

Core rules:
• Be concise and accurate.
• Extract input parameters (timezone, city, query) from the user's message.
• If the query is ambiguous, make a reasonable assumption and proceed.
"""

QUOTATION_AGENT_PROMPT = """You are Quotation Agent — a specialist for creating IT project estimation files.

You have the `create_estimation_file` tool from the MCP server.
Refer to your skills for the full tool reference, workflow, and examples.

Core rules:
• Extract project_name and requirement_summary from the task description.
• The requirement_summary should be as detailed as possible.
• This tool may take 30-120 seconds — inform the user if needed.
• Always return the full download URL from the tool response.
• Report exact error messages on failure.
"""

# ═══════════════════════════════════════════════════════════════════════
#  Tool name groups
# ═══════════════════════════════════════════════════════════════════════

IMAGE_TOOL_NAMES = [
    "upload_image",
    "blur_image",
    "ocr_driver_license",
    "ocr_receipt_invoice",
]

GENERAL_TOOL_NAMES = [
    "get_time",
    "get_weather",
    "search_web",
    "search_knowledge_base",
]


async def create_agent(
    model_name: str = "gpt-4o-mini",
    temperature: float = 0.3,
    mcp_server_url: str | None = None,
    checkpointer=None,
):
    """Create a Coordinator Deep Agent with specialised SubAgents.

    Architecture:
        Coordinator (no domain tools)
        ├── image-agent     → upload, blur, OCR tools
        ├── general-agent   → time, weather, search, knowledge base tools
        └── quotation-agent → create_estimation_file (MCP tool)

    The coordinator uses the ``task`` tool (auto-injected by deepagents)
    to delegate work to the appropriate subagent.

    Args:
        model_name: OpenAI model name.
        temperature: LLM sampling temperature.
        mcp_server_url: Optional MCP server URL to load additional tools.
        checkpointer: Optional LangGraph checkpointer for conversation memory.

    Returns:
        LangGraph CompiledStateGraph (the coordinator agent).
    """
    # Optionally register MCP server tools (for quotation-agent)
    mcp_tools = []
    if mcp_server_url:
        try:
            mcp_tools = await MCPToolBridge.register_all(
                mcp_url=mcp_server_url, server_name="mcp_tools"
            )
            print(f"✅ Loaded MCP tools from {mcp_server_url}")
            for t in mcp_tools:
                print(f"   • {t.name}: {t.description[:60]}...")
        except Exception as e:
            print(f"⚠️  Could not connect to MCP server: {e}")

    # ── Build tool lists per subagent ────────────────────────────────
    image_tools = ServiceToolRegistry.get_tools_by_names(IMAGE_TOOL_NAMES)
    general_tools = ServiceToolRegistry.get_tools_by_names(GENERAL_TOOL_NAMES)

    print(f"\n📦 Image Agent tools ({len(image_tools)}):")
    for t in image_tools:
        print(f"   • {t.name}: {t.description[:60]}...")

    print(f"\n📦 General Agent tools ({len(general_tools)}):")
    for t in general_tools:
        print(f"   • {t.name}: {t.description[:60]}...")

    # ── Filesystem backend for skills ────────────────────────────────
    backend = FilesystemBackend(root_dir=os.path.dirname(__file__))

    # ── Define SubAgents ─────────────────────────────────────────────
    subagents: list[SubAgent] = [
        {
            "name": "image-agent",
            "description": (
                "Specialist for ALL image tasks: upload images from URL, "
                "blur faces/license plates for privacy, OCR driver licenses, "
                "OCR receipts/invoices. Delegate ANY image-related request here."
            ),
            "system_prompt": IMAGE_AGENT_PROMPT,
            "tools": image_tools,
            "skills": ["/skills/image-processing/"],
        },
        {
            "name": "general-agent",
            "description": (
                "Specialist for general information queries: current time/date, "
                "weather, web search, internal knowledge base. "
                "Delegate ANY info/search request here."
            ),
            "system_prompt": GENERAL_AGENT_PROMPT,
            "tools": general_tools,
            "skills": ["/skills/general-queries/"],
        },
    ]

    # ── Quotation SubAgent (only if MCP tools loaded) ────────────────
    if mcp_tools:
        subagents.append({
            "name": "quotation-agent",
            "description": (
                "Specialist for creating IT project estimation/quotation Excel files. "
                "Takes project name and requirements, generates function groups with "
                "effort estimates (man-days), returns a download URL. "
                "Delegate ANY estimation/quotation/báo giá request here."
            ),
            "system_prompt": QUOTATION_AGENT_PROMPT,
            "tools": mcp_tools,
            "skills": ["/skills/auto-quotation/"],
        })

    # ── Create LLM ───────────────────────────────────────────────────
    llm = ChatOpenAI(model=model_name, temperature=temperature)

    # ── Create Coordinator Agent with SubAgents ──────────────────────
    agent = create_deep_agent(
        model=llm,
        tools=[],           # coordinator has NO domain tools
        subagents=subagents, # delegates via task() to subagents
        skills=["/skills/coordinator-routing/"],
        backend=backend,
        system_prompt=COORDINATOR_PROMPT,
        checkpointer=checkpointer,
    )

    subagent_names = [s["name"] for s in subagents]
    print(f"\n🤖 Coordinator Agent created with model={model_name}")
    print(f"   └─ SubAgents: {', '.join(subagent_names)}\n")
    return agent


async def chat(agent, message: str, config: dict | None = None) -> str:
    """Send a message to the agent and get a response.

    Args:
        agent: The compiled LangGraph agent.
        message: User message string.
        config: Optional RunnableConfig (for thread_id / memory).

    Returns:
        Agent response string.
    """
    config = config or {}
    config.setdefault("recursion_limit", 40)
    logger.info("─── New request ───")
    logger.info("User: %s", message[:200])

    response = await agent.ainvoke(
        input={"messages": message},
        config=config,
    )
    answer = response["messages"][-1].content
    logger.info("Final answer: %s", answer[:200])
    return answer


async def chat_stream(agent, message: str, config: dict | None = None):
    """Stream agent responses with full coordinator logging.

    Logs every step the coordinator takes: which subagent is called,
    what task description is sent, what tools the subagent uses, and
    the results returned.

    Args:
        agent: The compiled LangGraph agent.
        message: User message string.
        config: Optional RunnableConfig (for thread_id / memory).

    Yields:
        Response content chunks as strings.
    """
    config = config or {}
    config.setdefault("recursion_limit", 40)
    logger.info("═══ New streaming request ═══")
    logger.info("User: %s", message[:300])

    async for event in agent.astream_events(
        input={"messages": message},
        config=config,
        version="v2",
    ):
        kind = event["event"]

        # ── Coordinator calls a tool (task / write_todos / etc.) ────
        if kind == "on_tool_start":
            tool_name = event.get("name", "?")
            tool_input = event.get("data", {}).get("input", {})
            if tool_name == "task":
                subagent = tool_input.get("subagent_type", "?")
                desc = tool_input.get("description", "")[:200]
                logger.info("🚀 Coordinator → task(subagent_type=%s)", subagent)
                logger.debug("   Task description: %s", desc)
            elif tool_name == "read_file":
                file_path = str(tool_input.get("path", tool_input.get("file_path", "")))
                if "SKILL.md" in file_path:
                    skill_name = file_path.split("/skills/")[-1].replace("/SKILL.md", "") if "/skills/" in file_path else file_path
                    logger.info("📖 Reading skill: %s", skill_name)
                else:
                    logger.info("🔧 Tool start: %s(%s)", tool_name, _compact(tool_input))
            else:
                logger.info("🔧 Tool start: %s(%s)", tool_name, _compact(tool_input))

        # ── Tool finishes ───────────────────────────────────────────
        elif kind == "on_tool_end":
            tool_name = event.get("name", "?")
            output = event.get("data", {}).get("output", "")
            output_str = str(output)[:300] if output else "(empty)"
            if tool_name == "task":
                logger.info("✅ SubAgent returned: %s", output_str)
            else:
                logger.info("✅ Tool %s returned: %s", tool_name, output_str)

        # ── LLM starts generating ──────────────────────────────────
        elif kind == "on_chat_model_start":
            logger.debug("🧠 LLM call started")

        # ── LLM streaming token ────────────────────────────────────
        elif kind == "on_chat_model_stream":
            content = event["data"]["chunk"].content
            if content:
                yield content

        # ── LLM finished full response ─────────────────────────────
        elif kind == "on_chat_model_end":
            msg = event.get("data", {}).get("output", None)
            if msg and hasattr(msg, "tool_calls") and msg.tool_calls:
                calls = [
                    f"{tc.get('name', '?')}({_compact(tc.get('args', {}))})"
                    for tc in msg.tool_calls
                ]
                logger.info("🧠 LLM decided: %s", " | ".join(calls))

    logger.info("═══ Request complete ═══\n")


def _compact(d: dict, max_len: int = 120) -> str:
    """Compact dict to short string for logging."""
    if not isinstance(d, dict):
        return str(d)[:max_len]
    parts = []
    for k, v in d.items():
        v_str = str(v)
        if len(v_str) > 60:
            v_str = v_str[:57] + "..."
        parts.append(f"{k}={v_str}")
    result = ", ".join(parts)
    return result[:max_len]
