"""Anthropic Messages API provider 实现。

对齐 pi-ai 的 anthropic-messages 设计。
"""

import json
from typing import Iterator, List, Dict, Any, Optional, Union
from dataclasses import dataclass

import anthropic
from anthropic.types import (
    MessageCreateParams,
    ContentBlockParam,
    MessageParam,
    RawMessageStreamEvent,
)

from llm.types import (
    Context,
    ContentBlock as PyContentBlock,
    TextContent,
    ThinkingContent,
    ImageContent,
    ToolCall,
    Usage,
    UserMessage,
    AssistantMessage,
    ToolResultMessage,
    ToolDef,
    StopReason,
)
from llm.events import (
    AssistantEvent,
    StartEvent,
    TextStartEvent,
    TextDeltaEvent,
    TextEndEvent,
    ThinkingStartEvent,
    ThinkingDeltaEvent,
    ThinkingEndEvent,
    ToolCallStartEvent,
    ToolCallDeltaEvent,
    ToolCallEndEvent,
    DoneEvent,
    ErrorEvent,
)
from llm.base import Provider


def _convert_content_blocks(
    content: List[Union[TextContent, ImageContent]],
) -> List[ContentBlockParam]:
    """转换内容块到 Anthropic 格式。"""
    blocks: List[ContentBlockParam] = []
    for block in content:
        if isinstance(block, TextContent):
            blocks.append({
                "type": "text",
                "text": block.text,
            })
        elif isinstance(block, ImageContent):
            blocks.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": block.mime_type,
                    "data": block.data,
                },
            })
    return blocks


def _convert_message(msg: Union[UserMessage, AssistantMessage, ToolResultMessage]) -> Optional[MessageParam]:
    """转换我们的消息类型到 Anthropic MessageParam。"""
    if msg.role == "user":
        if isinstance(msg.content, str):
            return {
                "role": "user",
                "content": msg.content,
            }
        else:
            return {
                "role": "user",
                "content": _convert_content_blocks(msg.content),
            }
    elif msg.role == "assistant":
        blocks: List[Dict[str, Any]] = []
        for block in msg.content:
            if isinstance(block, TextContent):
                blocks.append({
                    "type": "text",
                    "text": block.text,
                })
            elif isinstance(block, ThinkingContent):
                if block.redacted and block.thinking_signature:
                    blocks.append({
                        "type": "redacted_thinking",
                        "data": block.thinking_signature,
                    })
                elif block.thinking:
                    blocks.append({
                        "type": "thinking",
                        "thinking": block.thinking,
                        "signature": block.thinking_signature or "",
                    })
            elif isinstance(block, ToolCall):
                blocks.append({
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.arguments,
                })
        if not blocks:
            return None
        return {
            "role": "assistant",
            "content": blocks,
        }
    elif msg.role == "toolResult":
        # Anthropic tool result 放在 user 角色
        content: List[ContentBlockParam] = [{
            "type": "tool_result",
            "tool_use_id": msg.tool_call_id,
            "content": _convert_content_blocks(msg.content) if msg.content else [],
            "is_error": msg.is_error,
        }]
        return {
            "role": "user",
            "content": content,
        }
    return None


def _convert_tools(tools: List[ToolDef]) -> List[Dict[str, Any]]:
    """转换工具定义到 Anthropic 格式。"""
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.parameters,
        }
        for tool in tools
    ]


def _map_stop_reason(reason: Optional[str]) -> StopReason:
    """映射 Anthropic stop reason 到我们的 StopReason。"""
    mapping: Dict[str, StopReason] = {
        "end_turn": "stop",
        "max_tokens": "length",
        "tool_use": "toolUse",
    }
    if reason is None:
        return "stop"
    return mapping.get(reason, "stop")


@dataclass
class AnthropicConfig:
    """Anthropic provider 配置。"""
    model: str
    api_key: str
    base_url: Optional[str] = None
    max_tokens: int = 4096
    temperature: Optional[float] = None
    thinking_enabled: bool = False
    thinking_budget_tokens: int = 1024


class AnthropicProvider(Provider):
    """Anthropic Messages API 提供商。"""

    def __init__(self, config: AnthropicConfig):
        self.config = config
        client_kwargs = {
            "api_key": config.api_key,
        }
        if config.base_url:
            client_kwargs["base_url"] = config.base_url
        self.client = anthropic.Anthropic(**client_kwargs)

    def stream(
        self,
        context: Context,
        api_key: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        signal: Optional[Any] = None,
    ) -> Iterator[AssistantEvent]:
        """流式返回增量事件。"""
        # 转换消息
        messages: List[MessageParam] = []
        for msg in context.messages:
            converted = _convert_message(msg)
            if converted is not None:
                messages.append(converted)

        # 构建参数
        params: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "max_tokens": max_tokens or self.config.max_tokens,
            "stream": True,
        }

        # system prompt
        if context.system_prompt:
            params["system"] = context.system_prompt

        # 工具
        if context.tools:
            params["tools"] = _convert_tools(context.tools)

        # 温度
        temp = temperature if temperature is not None else self.config.temperature
        if temp is not None:
            params["temperature"] = temp

        # thinking
        if self.config.thinking_enabled:
            params["thinking"] = {
                "type": "enabled",
                "budget_tokens": self.config.thinking_budget_tokens,
            }

        # 覆盖 api_key 不生效，因为 client 已经创建了 —— 需要重新创建的话用户自己处理
        if signal is not None and hasattr(signal, "abort"):
            # 处理 abort signal
            pass

        # 创建空的输出 AssistantMessage
        output: AssistantMessage = AssistantMessage(
            role="assistant",
            content=[],
            api="anthropic-messages",
            provider="anthropic",
            model=self.config.model,
            usage=Usage(input=0, output=0),
            stop_reason="stop",
            timestamp=context.messages[-1].timestamp if context.messages else 0,
        )

        # 输出 start 事件
        yield StartEvent(type="start", partial=output)

        # 用来 incremental parse tool call JSON
        partial_json: Dict[int, str] = {}  # index -> partial json

        try:
            stream = self.client.messages.create(**params)

            for event in stream:
                if signal and hasattr(signal, "aborted") and signal.aborted:
                    output.stop_reason = "aborted"
                    output.error_message = "Request aborted"
                    yield ErrorEvent(
                        type="error",
                        reason="aborted",
                        error=output,
                    )
                    return

                if isinstance(event, anthropic.types.RawMessageStartEvent):
                    # 记录 usage
                    output.usage.input = event.message.usage.input_tokens
                    output.usage.output = event.message.output_tokens
                    output.response_id = event.message.id

                elif isinstance(event, anthropic.types.RawContentBlockStartEvent):
                    if event.content_block.type == "text":
                        # 开始一个 text block
                        block = TextContent(type="text", text="")
                        output.content.append(block)
                        idx = len(output.content) - 1
                        yield TextStartEvent(
                            type="text_start",
                            content_index=idx,
                            partial=output,
                        )
                    elif event.content_block.type == "thinking":
                        block = ThinkingContent(type="thinking", thinking="")
                        output.content.append(block)
                        idx = len(output.content) - 1
                        yield ThinkingStartEvent(
                            type="thinking_start",
                            content_index=idx,
                            partial=output,
                        )
                    elif event.content_block.type == "redacted_thinking":
                        block = ThinkingContent(
                            type="thinking",
                            thinking="[Reasoning redacted]",
                            thinking_signature=event.content_block.data,
                            redacted=True,
                        )
                        output.content.append(block)
                        idx = len(output.content) - 1
                        yield ThinkingStartEvent(
                            type="thinking_start",
                            content_index=idx,
                            partial=output,
                        )
                    elif event.content_block.type == "tool_use":
                        block = ToolCall(
                            type="toolCall",
                            id=event.content_block.id,
                            name=event.content_block.name,
                            arguments={},
                        )
                        output.content.append(block)
                        idx = len(output.content) - 1
                        partial_json[idx] = ""
                        yield ToolCallStartEvent(
                            type="toolcall_start",
                            content_index=idx,
                            partial=output,
                        )

                elif isinstance(event, anthropic.types.RawContentBlockDeltaEvent):
                    delta = event.delta
                    idx = event.index
                    block = output.content[idx] if idx < len(output.content) else None

                    if hasattr(delta, "type") and delta.type == "text_delta":
                        if isinstance(block, TextContent):
                            block.text += delta.text
                            yield TextDeltaEvent(
                                type="text_delta",
                                content_index=idx,
                                delta=delta.text,
                                partial=output,
                            )
                    elif hasattr(delta, "type") and delta.type == "thinking_delta":
                        if isinstance(block, ThinkingContent):
                            block.thinking += delta.thinking
                            yield ThinkingDeltaEvent(
                                type="thinking_delta",
                                content_index=idx,
                                delta=delta.thinking,
                                partial=output,
                            )
                    elif hasattr(delta, "type") and delta.type == "input_json_delta":
                        if isinstance(block, ToolCall):
                            partial_json[idx] += delta.partial_json
                            # incremental parse
                            try:
                                block.arguments = json.loads(partial_json[idx])
                            except json.JSONDecodeError:
                                # 还没拼完，继续
                                pass
                            yield ToolCallDeltaEvent(
                                type="toolcall_delta",
                                content_index=idx,
                                delta=delta.partial_json,
                                partial=output,
                            )
                    elif hasattr(delta, "type") and delta.type == "signature_delta":
                        if isinstance(block, ThinkingContent):
                            if block.thinking_signature is None:
                                block.thinking_signature = ""
                            block.thinking_signature += delta.signature

                elif isinstance(event, anthropic.types.RawContentBlockStopEvent):
                    idx = event.index
                    block = output.content[idx] if idx < len(output.content) else None

                    if isinstance(block, TextContent):
                        yield TextEndEvent(
                            type="text_end",
                            content_index=idx,
                            content=block.text,
                            partial=output,
                        )
                    elif isinstance(block, ThinkingContent):
                        yield ThinkingEndEvent(
                            type="thinking_end",
                            content_index=idx,
                            content=block.thinking,
                            partial=output,
                        )
                    elif isinstance(block, ToolCall):
                        # final parse
                        if idx in partial_json:
                            try:
                                block.arguments = json.loads(partial_json[idx])
                            except json.JSONDecodeError:
                                # 即使解析失败也要继续，保留已经解析的
                                pass
                            del partial_json[idx]
                        yield ToolCallEndEvent(
                            type="toolcall_end",
                            content_index=idx,
                            tool_call=block,
                            partial=output,
                        )

                elif isinstance(event, anthropic.types.RawMessageDeltaEvent):
                    if event.delta.stop_reason:
                        output.stop_reason = _map_stop_reason(event.delta.stop_reason)
                    if event.usage:
                        if event.usage.output_tokens is not None:
                            output.usage.output = event.usage.output_tokens
                        if hasattr(event.usage, "cache_read_input_tokens"):
                            output.usage.cache_read = event.usage.cache_read_input_tokens
                        if hasattr(event.usage, "cache_creation_input_tokens"):
                            output.usage.cache_write = event.usage.cache_creation_input_tokens

                elif isinstance(event, anthropic.types.RawMessageStopEvent):
                    # 流式结束
                    pass

            # 计算 total tokens
            output.usage.total_tokens = (
                output.usage.input + output.usage.output +
                output.usage.cache_read + output.usage.cache_write
            )

            output.timestamp = int(round(output.timestamp * 1000) if output.timestamp else 0) or output.timestamp
            yield DoneEvent(
                type="done",
                reason=output.stop_reason,
                message=output,
            )

        except Exception as e:
            output.stop_reason = "error"
            output.error_message = str(e)
            yield ErrorEvent(
                type="error",
                reason="error",
                error=output,
            )
