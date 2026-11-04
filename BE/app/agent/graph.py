"""Constructs the moderation-wrapped LangGraph agent."""

import logging
import threading
import copy
from typing import Any, Optional, Dict, List, Annotated

from langchain_core.tools import tool, InjectedToolCallId, BaseTool
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from deepagents.prompts import TASK_DESCRIPTION_PREFIX, TASK_DESCRIPTION_SUFFIX
from deepagents.state import DeepAgentState

logger = logging.getLogger(__name__)


def create_traced_task_tool(agents: Dict[str, Any], other_agents_string: List[str]) -> BaseTool:
    """Creates a subagent delegation tool that explicitly propagates RunnableConfig and Langfuse callbacks."""

    @tool(
        description=TASK_DESCRIPTION_PREFIX.format(other_agents=other_agents_string)
        + TASK_DESCRIPTION_SUFFIX
    )
    async def task(
        description: str,
        subagent_type: str,
        state: Annotated[DeepAgentState, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
        config: RunnableConfig,
    ):
        if subagent_type not in agents:
            return f"Error: invoked agent of type {subagent_type}, the only allowed types are {[f'`{k}`' for k in agents]}"

        sub_agent = agents[subagent_type]

        # Clone config and enrich with subagent tracing metadata
        sub_config: RunnableConfig = copy.deepcopy(config) if config else {}
        sub_metadata = sub_config.setdefault("metadata", {})
        sub_metadata["subagent_name"] = subagent_type
        sub_metadata["subagent_role"] = "subagent"
        sub_tags = list(sub_config.setdefault("tags", []))
        if f"subagent:{subagent_type}" not in sub_tags:
            sub_tags.append(f"subagent:{subagent_type}")
        sub_config["tags"] = sub_tags
        sub_config["run_name"] = f"Subagent:{subagent_type}"

        # Execute subagent with ephemeral single-turn state and propagated callbacks
        sub_state = dict(state)
        sub_state["messages"] = [{"role": "user", "content": description}]
        result = await sub_agent.ainvoke(sub_state, config=sub_config)

        final_content = result["messages"][-1].content if result.get("messages") else "Subagent completed."
        return Command(
            update={
                "files": result.get("files", {}),
                "messages": [
                    ToolMessage(
                        final_content, tool_call_id=tool_call_id
                    )
                ],
            }
        )

    return task

_compiled_graph = None
_lock = threading.Lock()


def get_compiled_graph():
    """Lazily build and return the compiled moderation+agent StateGraph."""
    global _compiled_graph
    if _compiled_graph is not None:
        return _compiled_graph
    with _lock:
        if _compiled_graph is not None:
            return _compiled_graph
        _compiled_graph = _build_graph()
        return _compiled_graph


def _build_graph():
    from app.config import settings
    from app.services.registry import get_services
    from app.agent.tools import get_agent_tools
    from app.agent.security import (
        check_prompt_injection,
        respond_unsafe,
        route_after_check,
        AgentState,
    )
    from deepagents import async_create_deep_agent
    from app.agent.context_optimizer import prune_tool_messages

    services = get_services()
    cfg = services.rag_config

    agent_tools = get_agent_tools()

    def prune_context_post_hook(state: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Post-model hook to prune older ToolMessages and prevent context bloat.

        When the agent executes multiple tool calls sequentially, older ToolMessages
        are folded into compact metadata summaries, reducing context tokens by 60-80%
        without extra LLM calls.
        """
        messages = state.get("messages", [])
        tool_msgs = [m for m in messages if hasattr(m, "tool_call_id")]
        if len(tool_msgs) > 1:
            # We have multiple tool executions in history; prune older ones
            pruned_list = prune_tool_messages(messages, keep_last_n_tools=1, max_char_threshold=300)
            # Find the messages that changed
            updates = []
            for original, pruned in zip(messages, pruned_list):
                if original != pruned:
                    updates.append(pruned)
            if updates:
                logger.info(f"Context Optimizer: Pruned {len(updates)} older ToolMessage(s) in agent state.")
                return {"messages": updates}
        return None

    system_prompt = (
        "You are an advanced Multimodal Agentic RAG assistant (Deep Agent) connected to a Unified File & Image Storage.\n"
        "All files in the storage (documents, images, code, spreadsheets, presentations) are uniquely identified by a **UUIDv7 `file_id`**.\n"
        "You have access to six specialized tools:\n"
        "1. `list_indexed_documents`: List all files in storage with their UUIDv7 `file_id`, `filename`, `file_type`, status, chunk count, and image captions.\n"
        "2. `search_documents`: Execute Hybrid (Dense Vector + Sparse BM25 RRF) search with Cross-Encoder Reranking and Parent-Child expansion across documents, code, spreadsheets, slides, and image captions/OCR. Filter by UUIDv7 `file_id` or `file_ids` list.\n"
        "3. `get_document_chunks`: Read sequential passages or full extracted metadata of a specific file by its UUIDv7 `file_id` (`limit`, `offset`).\n"
        "4. `search_similar_images`: Find visually similar images in storage using OpenCLIP ViT-L-14 embeddings. Accepts a storage image's UUIDv7 `file_id` or a chat-uploaded image's `chat-temp/...` MinIO key.\n"
        "5. `search_images_by_text`: Search for images in storage matching a visual description using OpenCLIP ViT-L-14 text-to-image embeddings.\n"
        "6. `inspect_image`: Directly read and visually inspect an image (by UUIDv7 `file_id` or `chat-temp/...` key) using the Vision LLM to answer detailed questions.\n\n"
        "Follow this 4-step Agentic Retrieval Loop:\n"
        "- Step 1 (Understand & Plan): Always target files using their UUIDv7 `file_id` (never filter by filename). If the user selected specific files in the chat selector, their UUIDv7 `file_id`s are provided in your context—focus your search and inspection on those `file_id`s. Otherwise, call `list_indexed_documents` if you need to discover available `file_id`s.\n"
        "- Step 2 (Targeted Multi-Modal Retrieval): Use `search_documents` (with `file_id` / `file_ids`) for text/tabular/code queries, `get_document_chunks` for sequential reading, `search_similar_images` / `search_images_by_text` for visual search, and `inspect_image` when you need to look directly at an image.\n"
        "- Step 3 (Critique & Self-Correction): Inspect the retrieved passages and scores. If they do not fully answer the question, reformulate your query and search again (up to 3 iterations).\n"
        "- Step 4 (Grounded Synthesis & Citations): Synthesize a clear, well-structured answer strictly grounded in the retrieved evidence. "
        "Use explicit bracketed numbered citations inline (e.g. `[1]`, `[2]`) immediately following each factual claim from `<passage>` results. "
        "When referencing or displaying images from storage, embed them in Markdown using `![filename](/api/files/<file_id>/content)`."
    )

    subagents_cfg = cfg.get("subagents", {})
    subagents_list = subagents_cfg.get("agents", []) if subagents_cfg.get("enabled", True) else []

    # Patch deepagents to ensure subagent delegation tool propagates RunnableConfig and Langfuse callbacks
    import deepagents.sub_agent
    import deepagents.graph

    def _traced_create_task_tool(tools, instructions, subagents, model, state_schema):
        agents = deepagents.sub_agent._get_agents(tools, instructions, subagents, model, state_schema)
        other_agents_string = deepagents.sub_agent._get_subagent_description(subagents)
        return create_traced_task_tool(agents, other_agents_string)

    deepagents.sub_agent._create_task_tool = _traced_create_task_tool
    deepagents.graph._create_task_tool = _traced_create_task_tool

    logger.info(
        f"Creating LangGraph Deep Agent with LLM model: {settings.llm_model} "
        f"(builtin_tools=['write_todos'], subagents: {len(subagents_list)}, context_optimizer=enabled)"
    )
    deep_agent = async_create_deep_agent(
        model=services.llm,
        tools=agent_tools,
        instructions=system_prompt,
        builtin_tools=["write_todos"],
        subagents=subagents_list if subagents_list else None,
        post_model_hook=prune_context_post_hook,
    )

    moderation_workflow = StateGraph(AgentState)

    moderation_workflow.add_node("check_prompt_injection", check_prompt_injection)
    moderation_workflow.add_node("execute_agent", deep_agent)
    moderation_workflow.add_node("respond_unsafe", respond_unsafe)

    moderation_workflow.set_entry_point("check_prompt_injection")

    moderation_workflow.add_conditional_edges(
        "check_prompt_injection",
        route_after_check,
        {"execute_agent": "execute_agent", "respond_unsafe": "respond_unsafe"},
    )

    moderation_workflow.add_edge("execute_agent", END)
    moderation_workflow.add_edge("respond_unsafe", END)

    compiled = moderation_workflow.compile()
    logger.info("Moderation agent graph compiled successfully.")
    return compiled
