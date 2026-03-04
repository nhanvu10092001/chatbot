import os
from typing import Dict, Any, AsyncGenerator
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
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

load_dotenv()


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


class ChatAgent:
    def __init__(self):
        self.model = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0.7,
            api_key=os.getenv("OPENAI_API_KEY"),
        )

        self.graph = None

    async def setup(self):
        """Initialize graph (without checkpointer - lazy init per request)"""
        logger.info("Setting up ChatAgent")
        self.graph = self._create_graph()
        logger.info("ChatAgent graph created successfully")

    async def shutdown(self):
        """Clean up resources"""
        logger.info("ChatAgent shutdown completed")

    def _create_graph(self) -> StateGraph:
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._call_model)
        workflow.set_entry_point("agent")
        workflow.add_edge("agent", END)
        return workflow

    def _ensure_tool_response_pairs(
        self, messages: list[BaseMessage]
    ) -> list[BaseMessage]:
        """
        Ensure that every AIMessage with tool_calls has corresponding ToolMessages.
        Remove orphaned tool_calls without responses.
        """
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
        """Remove leading ToolMessages if any."""
        while messages and isinstance(messages[0], ToolMessage):
            logger.warning("Removing orphaned ToolMessage at start of message list")
            messages = messages[1:]
        return messages

    async def _call_model(self, state: AgentState) -> Dict[str, Any]:
        messages = state["messages"]

        system_message = """You are  Assistant, a helpful and knowledgeable AI assistant.
You help users with their questions, provide information, and assist with various tasks.

Guidelines:
- Be concise yet thorough in your responses
- Use markdown formatting for better readability
- If you're unsure about something, say so honestly
- Be professional and friendly
"""

        MAX_MESSAGES = int(os.getenv("MAX_MESSAGES", 20))

        # Clean messages
        cleaned_messages = self._ensure_tool_response_pairs(messages)
        trimmed_messages = (
            cleaned_messages[-MAX_MESSAGES:]
            if len(cleaned_messages) > MAX_MESSAGES
            else cleaned_messages
        )
        trimmed_messages = self._ensure_valid_message_start(trimmed_messages)

        full_messages = [SystemMessage(content=system_message)]
        full_messages.extend(trimmed_messages)

        response = await self.model.ainvoke(full_messages)
        return {"messages": [response]}

    async def stream_chat(
        self,
        message: str,
        thread_id: str,
        config: Dict[str, Any] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream chat response using LangGraph's astream_events with checkpointing"""

        user_message = {
            "messages": [HumanMessage(content=message)],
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
            logger.info(f"Starting chat stream for thread {thread_id}")
            checkpointer_context = AsyncPostgresSaver.from_conn_string(
                os.getenv("DATABASE_URL")
            )
            checkpointer = await checkpointer_context.__aenter__()
            await checkpointer.setup()

            # Compile graph with fresh checkpointer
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
