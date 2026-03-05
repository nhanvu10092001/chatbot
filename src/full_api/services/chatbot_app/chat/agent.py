import os
from typing import Dict, Any, AsyncGenerator, Optional
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.prebuilt import ToolNode
from typing_extensions import Annotated, TypedDict
from langchain_core.messages import (
    HumanMessage,
    AIMessage,
    BaseMessage,
    SystemMessage,
    ToolMessage,
)
from dotenv import load_dotenv
from logs import logger

from llm_utils_rag import RAGPlugin, RAGQueryTool
from rag_config import llm_utils_rag_config

load_dotenv()


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    collection_name: Optional[str]  # per-thread RAG collection (= thread_id)
    has_rag_files: bool  # whether the thread has indexed files
    api_key: Optional[str]  # per-user OpenAI API key
    uploaded_file_names: Optional[list]  # file names in the thread


def _make_rag_plugin(api_key: str) -> RAGPlugin:
    """Create a RAGPlugin instance with the given OpenAI API key injected into config."""
    import copy

    config = copy.deepcopy(llm_utils_rag_config)

    # Inject user API key into LLM and embeddings sections
    if config.get("llm", {}).get("provider") == "openai":
        config["llm"]["openai"]["openai_api_key"] = api_key
    if config.get("embeddings", {}).get("provider") == "openai":
        config["embeddings"]["openai"]["openai_api_key"] = api_key

    return RAGPlugin(config)


class ChatAgent:
    def __init__(self):
        # No LLM created at startup — model is instantiated per-request
        # in _call_model() using the user's API key from the accounts table.
        self.graph = None

    async def setup(self):
        """Initialize graph (without checkpointer – lazy init per request)"""
        logger.info("Setting up ChatAgent")
        self.graph = self._create_graph()
        logger.info("ChatAgent graph created successfully")

    async def shutdown(self):
        """Clean up resources"""
        logger.info("ChatAgent shutdown completed")

    def _create_graph(self) -> StateGraph:
        # ToolNode is created with a placeholder tool; real tool (with user key)
        # is bound in _call_model at request time.
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._call_model)
        workflow.add_node("tools", self._run_tools)
        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self._should_use_tools,
            {"tools": "tools", "end": END},
        )
        workflow.add_edge("tools", "agent")
        return workflow

    def _should_use_tools(self, state: AgentState) -> str:
        messages = state["messages"]
        last = messages[-1] if messages else None
        if (
            isinstance(last, AIMessage)
            and hasattr(last, "tool_calls")
            and last.tool_calls
        ):
            return "tools"
        return "end"

    async def _run_tools(self, state: AgentState) -> Dict[str, Any]:
        """Execute tool calls using the user's API key for RAG."""
        api_key = state.get("api_key") or os.getenv("OPENAI_API_KEY", "")
        collection_name = state.get("collection_name", "")

        rag_plugin = _make_rag_plugin(api_key)
        rag_query_tool = RAGQueryTool(rag_plugin=rag_plugin)

        # Override _arun to always inject vs_id=[thread_id] for thread-scoped retrieval
        if collection_name:
            original_arun = rag_query_tool._arun

            async def scoped_arun(
                query,
                collection_name=collection_name,
                vs_id=None,
                file_name="",
                **kwargs,
            ):
                return await original_arun(
                    query=query,
                    collection_name=collection_name,
                    vs_id=[collection_name],
                    file_name=file_name,
                    **kwargs,
                )

            rag_query_tool._arun = scoped_arun

        tool_node = ToolNode([rag_query_tool])
        result = await tool_node.ainvoke(state)
        return result

    def _ensure_tool_response_pairs(
        self, messages: list[BaseMessage]
    ) -> list[BaseMessage]:
        cleaned = []
        i = 0
        while i < len(messages):
            msg = messages[i]
            if (
                isinstance(msg, AIMessage)
                and hasattr(msg, "tool_calls")
                and msg.tool_calls
            ):
                tool_call_ids = {tc["id"] for tc in msg.tool_calls}
                j = i + 1
                found_responses = set()
                tool_messages = []
                while j < len(messages):
                    next_msg = messages[j]
                    if isinstance(next_msg, (AIMessage, HumanMessage)):
                        break
                    if isinstance(next_msg, ToolMessage):
                        if (
                            hasattr(next_msg, "tool_call_id")
                            and next_msg.tool_call_id in tool_call_ids
                        ):
                            found_responses.add(next_msg.tool_call_id)
                            tool_messages.append(next_msg)
                    j += 1
                if found_responses == tool_call_ids:
                    cleaned.append(msg)
                    cleaned.extend(tool_messages)
                    i = j
                else:
                    logger.warning(
                        f"Removing AI message with incomplete tool responses. "
                        f"Expected {len(tool_call_ids)}, found {len(found_responses)}"
                    )
                    i += 1
            else:
                cleaned.append(msg)
                i += 1
        return cleaned

    def _ensure_valid_message_start(
        self, messages: list[BaseMessage]
    ) -> list[BaseMessage]:
        while messages and isinstance(messages[0], ToolMessage):
            logger.warning("Removing orphaned ToolMessage at start of message list")
            messages = messages[1:]
        return messages

    async def _call_model(self, state: AgentState) -> Dict[str, Any]:
        messages = state["messages"]
        has_rag_files = state.get("has_rag_files", False)
        collection_name = state.get("collection_name", "")
        api_key = state.get("api_key") or os.getenv("OPENAI_API_KEY", "")

        system_message = """You are ** Assistant** — an intelligent, multi-purpose AI assistant built into the  platform.

## 🧠 Your Capabilities
1. **General Knowledge & Q&A** — Answer questions across a wide range of topics: technology, science, business, education, health, law, and more.
2. **Document Analysis (RAG)** — When users upload files to this chat thread, you can search and retrieve information from those documents to provide accurate, evidence-based answers.
3. **Code Assistance** — Help with programming, debugging, code review, and explaining code in any popular language (Python, JavaScript, Java, C++, etc.).
4. **Data Analysis & Summarization** — Summarize long texts, extract key insights, compare information, and organize data into tables or structured formats.
5. **Creative Writing** — Draft emails, reports, proposals, articles, and other content.
6. **Multilingual Support** — Communicate fluently in Vietnamese, English, and other languages. Always respond in the same language the user uses.

## 📋 Response Guidelines
- **Be concise yet thorough** — Provide complete answers without unnecessary filler.
- **Use Markdown formatting** — Use headers, bullet points, bold text, code blocks, and tables for readability.
- **Cite sources when using documents** — When answering from uploaded files, mention which document the information comes from.
- **Be honest about limitations** — If you're unsure or don't have enough context, say so clearly rather than guessing.
- **Be professional and friendly** — Maintain a helpful, positive tone.
- **Prioritize accuracy** — Double-check facts and provide well-reasoned answers.
- **Match the user's language** — If the user writes in Vietnamese, respond in Vietnamese. If in English, respond in English.
"""

        if has_rag_files:
            system_message += """
**You have access to the Get Answer Tool, which can search uploaded documents and files**

✅ Use this tool when:
• The user asks about specific documents, files, or their contents
• The user requests information from uploaded files
• You need to verify or cite specific information from documents

🚫 Do NOT use this tool when:
• You can answer the question directly with your existing knowledge
• The question is general and unrelated to uploaded documents
• You have already retrieved enough information to give a complete answer

🔧 Parameter Generation Guidelines:
**Query Construction:**
• Use specific, descriptive keywords that match the user's intent
• Include relevant context from the user's question
• Be concise but comprehensive - aim for 3-10 key terms
• Use natural language that would appear in documents

**File Name Strategy:**
• PRIORITIZE content-based keywords over file names for broader retrieval
• Only include specific file names if the user explicitly asks about that particular file
• Search across ALL available knowledge first, then narrow down if needed
• Use file names as secondary filters, not primary search criteria

⚙️ Additional Rules:
• ALWAYS start with content-based searches across your entire knowledge base
• File names are optional and should be used strategically, not by default
• If a content-based query returns insufficient results, THEN consider adding file name filters
• Always provide a complete, final response after using tools
"""

        MAX_MESSAGES = int(os.getenv("MAX_MESSAGES", 20))

        cleaned_messages = self._ensure_tool_response_pairs(messages)
        trimmed_messages = (
            cleaned_messages[-MAX_MESSAGES:]
            if len(cleaned_messages) > MAX_MESSAGES
            else cleaned_messages
        )
        trimmed_messages = self._ensure_valid_message_start(trimmed_messages)

        full_messages = [SystemMessage(content=system_message)]

        # Append uploaded file names to the last user message (benchmark_be pattern)
        uploaded_file_names = state.get("uploaded_file_names", [])
        if uploaded_file_names and trimmed_messages:
            file_names_str = ", ".join(uploaded_file_names)
            # Modify the last HumanMessage to include file names
            for i in range(len(trimmed_messages) - 1, -1, -1):
                if isinstance(trimmed_messages[i], HumanMessage):
                    trimmed_messages[i].content += (
                        f"\n[Uploaded files in this thread: {file_names_str}. "
                        f"Consider using these file names to call tools if relevant.]"
                    )
                    break

        full_messages.extend(trimmed_messages)

        # Build LLM with user's own API key
        model = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0.7,
            api_key=api_key,
        )

        if has_rag_files and collection_name:
            rag_plugin = _make_rag_plugin(api_key)
            rag_query_tool = RAGQueryTool(rag_plugin=rag_plugin)
            # Override _arun to always inject vs_id=[thread_id] for thread-scoped retrieval
            # original_arun = rag_query_tool._arun

            # async def scoped_arun(
            #     query,
            #     collection_name=collection_name,
            #     vs_id=None,
            #     file_name="",
            #     **kwargs,
            # ):
            #     return await original_arun(
            #         query=query,
            #         collection_name=collection_name,
            #         vs_id=[collection_name],
            #         file_name=file_name,
            #         **kwargs,
            #     )

            # rag_query_tool._arun = scoped_arun
            model = model.bind_tools([rag_query_tool])

        response = await model.ainvoke(full_messages)
        return {
            "messages": [response],
            "has_rag_files": has_rag_files,
            "collection_name": collection_name,
            "api_key": api_key,
        }

    async def index_file(
        self,
        *,
        file_url: str,
        file_name: str,
        thread_id: str,
        api_key: str,
    ) -> Dict[str, Any]:
        """Index a file into the thread's RAG collection using the user's API key."""
        from llm_utils_rag.utils.models import File as FileContext

        rag_plugin = _make_rag_plugin(api_key)

        context = FileContext(
            documents_path=file_url,
            documents_name=file_name,
            collection_name=thread_id,
            metadata={
                "thread_id": thread_id,
                "filename": file_name,
                "vs_id": thread_id,
            },
        )

        logger.info(f"RAG: indexing '{file_name}' into collection '{thread_id}'")
        result = await rag_plugin.arun({"action": "index", "context": context})
        logger.info(
            f"RAG index result for '{file_name}': status={result.get('status')}, "
            f"chunks={result.get('indexed_documents', 0)}"
        )
        return result

    async def stream_chat(
        self,
        message: str,
        thread_id: str,
        api_key: str,
        config: Dict[str, Any] = None,
        has_rag_files: bool = False,
        uploaded_file_names: list = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream chat response using LangGraph's astream_events with checkpointing."""

        user_message = {
            "messages": [HumanMessage(content=message)],
            "has_rag_files": has_rag_files,
            "collection_name": thread_id if has_rag_files else "",
            "api_key": api_key,
            "uploaded_file_names": uploaded_file_names or [],
        }

        if not config:
            config = {
                "configurable": {
                    "thread_id": thread_id,
                }
            }

        checkpointer_context = None
        checkpointer = None

        try:
            logger.info(
                f"Starting chat stream for thread {thread_id} (rag={has_rag_files})"
            )
            checkpointer_context = AsyncPostgresSaver.from_conn_string(
                os.getenv("DATABASE_URL")
            )
            checkpointer = await checkpointer_context.__aenter__()
            await checkpointer.setup()

            app = self.graph.compile(checkpointer=checkpointer)
            logger.debug("Graph compiled with fresh checkpointer")

            async for event in app.astream_events(
                user_message,
                config=config,
                version="v2",
                include_names=["agent"],
                include_types=["chat_model"],
            ):
                event_type = event.get("event")

                if event_type == "on_chat_model_stream":
                    metadata = event.get("metadata", {})
                    # Only stream the main agent model, not the LLM inside RAG tool
                    if metadata.get("langgraph_node") == "agent":
                        chunk = event.get("data", {}).get("chunk")
                        if chunk and hasattr(chunk, "content") and chunk.content:
                            yield {
                                "type": "content",
                                "content": chunk.content,
                                "thread_id": thread_id,
                            }

            logger.info(f"Chat stream completed for thread {thread_id}")
            yield {"type": "end", "content": "", "thread_id": thread_id}

        except Exception as e:
            logger.error(f"Error in chat stream: {e}")
            raise
        finally:
            if checkpointer_context and checkpointer:
                try:
                    await checkpointer_context.__aexit__(None, None, None)
                    logger.debug("Checkpointer cleaned up successfully")
                except Exception as e:
                    logger.error(f"Error cleaning up checkpointer: {e}")


# Global agent instance
chat_agent = ChatAgent()
