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


_dynamic_graphs: Dict[tuple, Any] = {}
_lock = threading.Lock()


def get_compiled_graph(
    model_id: Optional[str] = None,
    temperature: Optional[float] = None,
    enabled_tools: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    thinking_mode: bool = False,
):
    """Retrieve or build a compiled LangGraph agent graph for the specified configuration and user.

    Caches graphs dynamically by (user_id, model_id, temperature, enabled_tools, thinking_mode).
    """
    tools_key = (
        ("*",)
        if (enabled_tools is None or "*" in enabled_tools)
        else tuple(sorted(set(str(t).strip() for t in enabled_tools if str(t).strip())))
    )
    cache_key = (
        (user_id or "default").strip(),
        (model_id or "").strip(),
        round(float(temperature), 2) if temperature is not None else -1.0,
        tools_key,
        bool(thinking_mode),
    )
    with _lock:
        if cache_key in _dynamic_graphs:
            return _dynamic_graphs[cache_key]
        built = _build_graph(
            model_id=model_id,
            temperature=temperature,
            enabled_tools=list(tools_key) if tools_key != ("*",) else None,
            user_id=user_id,
            thinking_mode=thinking_mode,
        )
        _dynamic_graphs[cache_key] = built
        return built


def invalidate_agent_graph_cache(user_id: Optional[str] = None) -> None:
    """Invalidate cached compiled LangGraph agents for a user or entirely."""
    with _lock:
        if user_id:
            uid = user_id.strip()
            keys_to_remove = [k for k in _dynamic_graphs.keys() if k[0] == uid]
            for k in keys_to_remove:
                _dynamic_graphs.pop(k, None)
            logger.info(f"Invalidated {len(keys_to_remove)} cached agent graphs for user '{user_id}'")
        else:
            _dynamic_graphs.clear()
            logger.info("Invalidated all cached agent graphs")


def _build_graph(
    model_id: Optional[str] = None,
    temperature: Optional[float] = None,
    enabled_tools: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    thinking_mode: bool = False,
):
    from app.services.registry import get_services
    from app.agent.llm import get_llm_for_model
    from app.agent.tools import get_agent_tools
    from app.agent.security import (
        check_prompt_injection,
        respond_unsafe,
        route_after_check,
        AgentState,
    )
    from deepagents import async_create_deep_agent
    from app.agent.context_optimizer import prune_tool_messages, get_pruned_tool_detail

    services = get_services()
    cfg = services.rag_config

    active_llm = get_llm_for_model(
        model_id=model_id,
        temperature=temperature,
        user_id=user_id,
        thinking_mode=thinking_mode,
    )

    agent_tools = get_agent_tools(enabled_tool_names=enabled_tools)

    # Load and wrap user-managed dynamic MCP tools
    user_mcp_tools = []
    if user_id:
        try:
            from app.services.mcp_service import get_user_dynamic_mcp_tools
            user_mcp_tools = get_user_dynamic_mcp_tools(user_id=user_id, enabled_tool_names=enabled_tools)
            if user_mcp_tools:
                logger.info(f"Loaded {len(user_mcp_tools)} dynamic MCP tools for user '{user_id}'")
        except Exception as mcp_err:
            logger.warning(f"Failed to load dynamic MCP tools for user '{user_id}': {mcp_err}")

    # Load and wrap user-connected Nango personal tools (Gmail, Calendar, Outlook, etc.)
    user_nango_tools = []
    if user_id:
        try:
            from app.services.nango_service import get_user_personal_tools
            user_nango_tools = get_user_personal_tools(user_id=user_id)
            if user_nango_tools:
                logger.info(f"Loaded {len(user_nango_tools)} Nango personal tools for user '{user_id}'")
        except Exception as nango_err:
            logger.warning(f"Failed to load Nango tools for user '{user_id}': {nango_err}")

    all_agent_tools = agent_tools + [get_pruned_tool_detail] + user_mcp_tools + user_nango_tools

    def prune_context_post_hook(state: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Post-model hook to prune older ToolMessages and prevent context bloat.

        Turn-Aware Pruning (1 turn = 1 user chat turn):
        Preserves all tool outputs within the current active chat turn (`keep_recent_turns=1`) intact,
        only folding lengthy ToolMessages from older conversation turns to save context tokens.
        """
        messages = state.get("messages", [])
        tool_msgs = [m for m in messages if hasattr(m, "tool_call_id")]
        if tool_msgs:
            pruned_list = prune_tool_messages(
                messages,
                max_char_threshold=300,
                keep_recent_turns=10,
            )
            # Find the messages that changed
            updates = []
            for original, pruned in zip(messages, pruned_list):
                if original != pruned:
                    updates.append(pruned)
            if updates:
                logger.info(f"Context Optimizer: Pruned {len(updates)} older ToolMessage(s) in agent state.")
                return {"messages": updates}
        return None

    from app.prompts import load_prompt

    system_prompt = load_prompt("coordinator_system.md")

    subagents_cfg = cfg.get("subagents", {})
    raw_subagents = subagents_cfg.get("agents", []) if subagents_cfg.get("enabled", True) else []
    subagents_list = []
    for sa in raw_subagents:
        sa_copy = dict(sa)
        prompt_file = sa_copy.get("prompt_file")
        if prompt_file and not sa_copy.get("prompt"):
            sa_copy["prompt"] = load_prompt(prompt_file)
        subagents_list.append(sa_copy)

    # Patch deepagents to ensure subagent delegation tool propagates RunnableConfig and Langfuse callbacks,
    # and bind built-in filesystem tools (ls, read_file, write_file, edit_file) to the isolated sandbox environment.
    import deepagents.tools
    import deepagents.sub_agent
    import deepagents.graph
    from app.agent.tools.sandbox_tools import (
        sandbox_edit_file,
        sandbox_ls,
        sandbox_read_file,
        sandbox_write_file,
    )

    def _traced_create_task_tool(tools, instructions, subagents, model, state_schema):
        agents = deepagents.sub_agent._get_agents(tools, instructions, subagents, model, state_schema)
        other_agents_string = deepagents.sub_agent._get_subagent_description(subagents)
        return create_traced_task_tool(agents, other_agents_string)

    deepagents.sub_agent._create_task_tool = _traced_create_task_tool
    deepagents.graph._create_task_tool = _traced_create_task_tool

    deepagents.tools.ls = sandbox_ls
    deepagents.tools.read_file = sandbox_read_file
    deepagents.tools.write_file = sandbox_write_file
    deepagents.tools.edit_file = sandbox_edit_file

    deepagents.graph.ls = sandbox_ls
    deepagents.graph.read_file = sandbox_read_file
    deepagents.graph.write_file = sandbox_write_file
    deepagents.graph.edit_file = sandbox_edit_file

    builtin_tool_names = ["write_todos", "write_file", "read_file", "ls", "edit_file"]
    logger.info(
        f"Creating LangGraph Daily Agent with LLM model: {model_id or '(user-configured)'} "
        f"(system_tools={len(agent_tools)}, mcp_tools={len(user_mcp_tools)}, total={len(all_agent_tools)}, "
        f"builtin_tools={builtin_tool_names}, subagents={len(subagents_list)}, context_optimizer=enabled)"
    )
    deep_agent = async_create_deep_agent(
        model=active_llm,
        tools=all_agent_tools,
        instructions=system_prompt,
        builtin_tools=builtin_tool_names,
        subagents=subagents_list if subagents_list else None,
        post_model_hook=prune_context_post_hook,
    )

    def inject_daily_context(state: AgentState, config: Optional[RunnableConfig] = None) -> dict[str, Any]:
        """Inject dynamic runtime context (current time, memories, tasks, skills, style, project, thinking mode) after security check."""
        from langchain_core.messages import HumanMessage
        from app.services.chat_stream_service import _build_daily_runtime_context, _build_turn_feature_directives

        messages = list(state.get("messages", []))
        if not messages:
            return {}

        cfg_dict = config.get("configurable", {}) if (config and isinstance(config, dict)) else {}
        runtime_ctx = _build_daily_runtime_context(user_id=cfg_dict.get("user_id"))
        feature_directives = _build_turn_feature_directives(cfg_dict)
        combined_prefix = f"{runtime_ctx}\n\n{feature_directives}".strip() if feature_directives else runtime_ctx

        # Attach runtime context to the latest HumanMessage so it is available to the agent
        # without creating duplicate SystemMessages or interfering with check_prompt_injection.
        for idx in range(len(messages) - 1, -1, -1):
            msg = messages[idx]
            if isinstance(msg, HumanMessage):
                raw_text = str(msg.content or "")
                if "<daily_runtime_context>" not in raw_text:
                    enriched_msg = HumanMessage(
                        content=f"{combined_prefix}\n\n{raw_text}".strip(),
                        id=msg.id,
                    )
                    return {"messages": [enriched_msg]}
                break
        return {}

    moderation_workflow = StateGraph(AgentState)

    async def _check_prompt_injection(state: AgentState, config: Optional[RunnableConfig] = None) -> dict[str, Any]:
        """Run prompt injection guardrail check using the user's active LLM."""
        return await check_prompt_injection(state, llm=active_llm, config=config)

    moderation_workflow.add_node("check_prompt_injection", _check_prompt_injection)
    moderation_workflow.add_node("inject_daily_context", inject_daily_context)
    moderation_workflow.add_node("execute_agent", deep_agent)
    moderation_workflow.add_node("respond_unsafe", respond_unsafe)

    moderation_workflow.set_entry_point("check_prompt_injection")

    moderation_workflow.add_conditional_edges(
        "check_prompt_injection",
        route_after_check,
        {"execute_agent": "inject_daily_context", "respond_unsafe": "respond_unsafe"},
    )

    moderation_workflow.add_edge("inject_daily_context", "execute_agent")
    moderation_workflow.add_edge("execute_agent", END)
    moderation_workflow.add_edge("respond_unsafe", END)

    compiled = moderation_workflow.compile()
    logger.info("Moderation agent graph compiled successfully.")
    return compiled
