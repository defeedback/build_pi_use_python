"""统一消息模型类型定义，对齐 pi-ai 设计。"""

from dataclasses import dataclass
from typing import Literal, TypeAlias, List, Optional, Dict, Any


# 内容块类型
@dataclass
class TextContent:
    type: Literal["text"]
    text: str
    text_signature: Optional[str] = None


@dataclass
class ThinkingContent:
    type: Literal["thinking"]
    thinking: str
    thinking_signature: Optional[str] = None
    redacted: Optional[bool] = None


@dataclass
class ImageContent:
    type: Literal["image"]
    data: str  # base64 encoded
    mime_type: str


@dataclass
class ToolCall:
    type: Literal["toolCall"]
    id: str
    name: str
    arguments: Dict[str, Any]
    thought_signature: Optional[str] = None


ContentBlock: TypeAlias = TextContent | ThinkingContent | ImageContent | ToolCall


@dataclass
class Usage:
    """Token 使用统计。"""
    input: int
    output: int
    cache_read: int = 0
    cache_write: int = 0
    cache_write_1h: int = 0
    reasoning: Optional[int] = None
    total_tokens: int = 0
    cost: Optional[Dict[str, float]] = None


StopReason: TypeAlias = Literal["stop", "length", "toolUse", "error", "aborted"]


@dataclass
class UserMessage:
    role: Literal["user"]
    content: str | List[TextContent | ImageContent]
    timestamp: int  # milliseconds unix timestamp


@dataclass
class AssistantMessage:
    role: Literal["assistant"]
    content: List[ContentBlock]
    api: str
    provider: str
    model: str
    usage: Usage
    stop_reason: StopReason
    timestamp: int  # milliseconds unix timestamp
    response_model: Optional[str] = None
    response_id: Optional[str] = None
    error_message: Optional[str] = None


@dataclass
class ToolResultMessage:
    role: Literal["toolResult"]
    tool_call_id: str
    tool_name: str
    content: List[TextContent | ImageContent]
    is_error: bool
    timestamp: int
    details: Optional[Dict[str, Any]] = None
    usage: Optional[Usage] = None
    added_tool_names: Optional[List[str]] = None


Message: TypeAlias = UserMessage | AssistantMessage | ToolResultMessage


@dataclass
class ToolDef:
    """工具定义，传给 LLM 的描述。"""
    name: str
    description: str
    parameters: Dict[str, Any]  # JSON Schema


@dataclass
class Context:
    """统一上下文，传给任何 provider。"""
    messages: List[Message]
    system_prompt: Optional[str] = None
    tools: Optional[List[ToolDef]] = None
