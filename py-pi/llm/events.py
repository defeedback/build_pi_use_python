"""统一流式增量事件定义，对齐 pi-ai 设计。"""

from dataclasses import dataclass
from typing import Literal, Union, Optional, TypeAlias

from llm.types import AssistantMessage, ToolCall


@dataclass
class StartEvent:
    """初始部分消息。"""
    type: Literal["start"]
    partial: AssistantMessage


@dataclass
class TextStartEvent:
    type: Literal["text_start"]
    content_index: int
    partial: AssistantMessage


@dataclass
class TextDeltaEvent:
    type: Literal["text_delta"]
    content_index: int
    delta: str
    partial: AssistantMessage


@dataclass
class TextEndEvent:
    type: Literal["text_end"]
    content_index: int
    content: str
    partial: AssistantMessage


@dataclass
class ThinkingStartEvent:
    type: Literal["thinking_start"]
    content_index: int
    partial: AssistantMessage


@dataclass
class ThinkingDeltaEvent:
    type: Literal["thinking_delta"]
    content_index: int
    delta: str
    partial: AssistantMessage


@dataclass
class ThinkingEndEvent:
    type: Literal["thinking_end"]
    content_index: int
    content: str
    partial: AssistantMessage


@dataclass
class ToolCallStartEvent:
    type: Literal["toolcall_start"]
    content_index: int
    partial: AssistantMessage


@dataclass
class ToolCallDeltaEvent:
    type: Literal["toolcall_delta"]
    content_index: int
    delta: str
    partial: AssistantMessage


@dataclass
class ToolCallEndEvent:
    type: Literal["toolcall_end"]
    content_index: int
    tool_call: ToolCall
    partial: AssistantMessage


@dataclass
class DoneEvent:
    type: Literal["done"]
    reason: Literal["stop", "length", "toolUse"]
    message: AssistantMessage


@dataclass
class ErrorEvent:
    type: Literal["error"]
    reason: Literal["aborted", "error"]
    error: AssistantMessage


AssistantEvent: TypeAlias = Union[
    StartEvent,
    TextStartEvent, TextDeltaEvent, TextEndEvent,
    ThinkingStartEvent, ThinkingDeltaEvent, ThinkingEndEvent,
    ToolCallStartEvent, ToolCallDeltaEvent, ToolCallEndEvent,
    DoneEvent, ErrorEvent,
]
