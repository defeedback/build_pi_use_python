"""Provider 协议基类。

所有 LLM 提供商都必须实现这个协议，这样上层 Agent Loop 不需要修改就能切换提供商。
"""

from abc import ABC, abstractmethod
from typing import Iterator, Optional

from llm.types import Context
from llm.events import AssistantEvent


class Provider(ABC):
    """LLM 提供商抽象协议。"""

    @abstractmethod
    def stream(
        self,
        context: Context,
        api_key: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        signal: Optional[any] = None,
    ) -> Iterator[AssistantEvent]:
        """流式返回 AssistantEvent 增量事件。

        Args:
            context: 统一上下文（system_prompt + messages + tools）
            api_key: 可选 API key 覆盖默认
            max_tokens: 可选最大输出 token 数
            temperature: 可选温度
            signal: 中止信号（threading.Event 或 asyncio.Event）

        Yields:
            增量事件序列，最后必须是 DoneEvent 或 ErrorEvent
        """
        pass
