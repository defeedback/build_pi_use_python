"""LLM 层测试。"""

import pytest
from datetime import datetime

from llm.types import (
    UserMessage,
    AssistantMessage,
    ToolResultMessage,
    ToolDef,
    Context,
    Usage,
    TextContent,
    ToolCall,
)
from llm.events import AssistantEvent, StartEvent, TextDeltaEvent, DoneEvent
from llm.base import Provider
from llm.anthropic import AnthropicProvider, AnthropicConfig


def test_types_can_be_imported():
    """测试所有类型能正确导入。"""
    assert UserMessage is not None
    assert AssistantMessage is not None
    assert ToolResultMessage is not None
    assert ToolDef is not None
    assert Context is not None
    assert Usage is not None


def test_context_creation():
    """测试创建 Context。"""
    msg = UserMessage(
        role="user",
        content="Hello",
        timestamp=int(datetime.now().timestamp() * 1000),
    )
    context = Context(
        system_prompt="You are a helpful assistant.",
        messages=[msg],
        tools=None,
    )
    assert context.system_prompt == "You are a helpful assistant."
    assert len(context.messages) == 1


def test_anthropic_provider_creation():
    """测试创建 Anthropic provider。"""
    config = AnthropicConfig(
        model="claude-3-5-sonnet-20241022",
        api_key="fake-key",
    )
    provider = AnthropicProvider(config)
    assert provider is not None
    assert provider.config.model == "claude-3-5-sonnet-20241022"


def test_assistant_message_with_tool_call():
    """测试包含 tool call 的 assistant 消息。"""
    tool_call = ToolCall(
        type="toolCall",
        id="tool-1",
        name="read_file",
        arguments={"path": "test.py"},
    )
    text = TextContent(type="text", text="Let me read that file:")
    msg = AssistantMessage(
        role="assistant",
        content=[text, tool_call],
        api="anthropic-messages",
        provider="anthropic",
        model="claude-3-5-sonnet-20241022",
        usage=Usage(input=10, output=20),
        stop_reason="toolUse",
        timestamp=int(datetime.now().timestamp() * 1000),
    )
    assert len(msg.content) == 2
    assert msg.stop_reason == "toolUse"
