"""Unit tests for message sanitization, normalization, and chat resilience."""

import pytest
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from app.schemas.chat import Message
from app.agent.context_optimizer import sanitize_and_normalize_messages, trim_chat_history


def test_sanitize_empty_and_whitespace_messages():
    raw = [
        HumanMessage(content="Hello"),
        AIMessage(content="   "),
        HumanMessage(content="What is this?"),
        AIMessage(content=""),
        HumanMessage(content="Please respond"),
    ]
    cleaned = sanitize_and_normalize_messages(raw)
    # Should discard the empty AIMessages and merge consecutive HumanMessages
    assert len(cleaned) == 1
    assert isinstance(cleaned[0], HumanMessage)
    assert cleaned[0].content == "Hello\n\nWhat is this?\n\nPlease respond"


def test_sanitize_error_flagged_messages():
    raw = [
        Message(role="user", content="Question 1"),
        Message(role="assistant", content="An error occurred during processing. Please try again.", error=True),
        Message(role="user", content="Question 2"),
    ]
    cleaned = sanitize_and_normalize_messages(raw)
    # The error message is removed, and user messages are merged
    assert len(cleaned) == 1
    assert isinstance(cleaned[0], HumanMessage)
    assert "Question 1" in cleaned[0].content
    assert "Question 2" in cleaned[0].content


def test_sanitize_known_error_patterns_in_assistant_message():
    raw = [
        {"role": "user", "content": "Tell me about files"},
        {"role": "assistant", "content": "An error occurred during processing. Please try again."},
        {"role": "user", "content": "Try again please"},
    ]
    cleaned = sanitize_and_normalize_messages(raw)
    assert len(cleaned) == 1
    assert isinstance(cleaned[0], HumanMessage)
    assert "Tell me about files" in cleaned[0].content
    assert "Try again please" in cleaned[0].content


def test_sanitize_orphaned_leading_ai_message():
    raw = [
        AIMessage(content="I am a chatbot from a broken session"),
        HumanMessage(content="Hello there"),
        AIMessage(content="Hi! How can I help you?"),
        HumanMessage(content="Show me file 1"),
    ]
    cleaned = sanitize_and_normalize_messages(raw)
    assert len(cleaned) == 3
    assert isinstance(cleaned[0], HumanMessage)
    assert cleaned[0].content == "Hello there"
    assert isinstance(cleaned[1], AIMessage)
    assert cleaned[1].content == "Hi! How can I help you?"
    assert isinstance(cleaned[2], HumanMessage)
    assert cleaned[2].content == "Show me file 1"


def test_sanitize_alternating_roles_guarantee():
    # Consecutive AI and consecutive Human
    raw = [
        HumanMessage(content="Part 1"),
        HumanMessage(content="Part 2"),
        AIMessage(content="Response 1"),
        AIMessage(content="Response 2"),
        HumanMessage(content="Next query"),
    ]
    cleaned = sanitize_and_normalize_messages(raw)
    assert len(cleaned) == 3
    assert isinstance(cleaned[0], HumanMessage)
    assert cleaned[0].content == "Part 1\n\nPart 2"
    assert isinstance(cleaned[1], AIMessage)
    assert cleaned[1].content == "Response 1\n\nResponse 2"
    assert isinstance(cleaned[2], HumanMessage)
    assert cleaned[2].content == "Next query"


def test_trim_chat_history_with_sanitization():
    raw = [
        SystemMessage(content="System instruction"),
        AIMessage(content="Orphaned response"),
        HumanMessage(content="Question 1"),
        AIMessage(content="Answer 1"),
        HumanMessage(content="Question 2"),
        AIMessage(content="Internal Server Error: 500", error=True),
        HumanMessage(content="Question 3"),
    ]
    trimmed = trim_chat_history(raw, max_messages=10)
    # SystemMessage at 0
    assert isinstance(trimmed[0], SystemMessage)
    # Then HumanMessage(Question 1)
    assert isinstance(trimmed[1], HumanMessage)
    assert trimmed[1].content == "Question 1"
    # Then AIMessage(Answer 1)
    assert isinstance(trimmed[2], AIMessage)
    assert trimmed[2].content == "Answer 1"
    # Then merged HumanMessage(Question 2 + Question 3)
    assert isinstance(trimmed[3], HumanMessage)
    assert "Question 2" in trimmed[3].content
    assert "Question 3" in trimmed[3].content
    assert len(trimmed) == 4
