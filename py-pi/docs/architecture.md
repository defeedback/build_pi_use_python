# Py-Pi 架构设计

四层架构（对齐 Pi Agent Harness 设计，依赖方向向下）：

```
┌─────────────────────────────────────────────────────┐
│  cli/   ——  入口与 I/O                                │
│    * 参数解析、print-mode / interactive-mode 分发       │
│    * 订阅 Agent 事件流，渲染到终端                     │
│    * 不包含业务逻辑，只做 I/O 转换                    │
└─────────────────────────────────────────────────────┘
                              ↑
                              │
┌─────────────────────────────────────────────────────┐
│  agent/  ——  Agent 核心循环                            │
│    * 双层 runLoop：流式获取回复 → 执行工具 → 结果回上下文  │
│    * Agent 状态机：idle/running，消息排队（steering/followUp）│
│    * 会话持久化（JSONL）、上下文压缩                      │
│    * 不依赖具体 UI，只发事件                            │
└─────────────────────────────────────────────────────┘
                              ↑
                              │
┌─────────────────────────────────────────────────────┐
│  tools/  ——  工具实现                                 │
│    * Tool 协议基类                                    │
│    * 内置工具：read_file / bash / edit_file / write_file│
│    * 工具注册表，导出给 LLM 用的工具描述               │
└─────────────────────────────────────────────────────┘
                              ↑
                              │
┌─────────────────────────────────────────────────────┐
│  llm/   ——  LLM 抽象层                                │
│    * 统一消息模型：Message / ToolCall / Context         │
│    * 统一流式事件：AssistantEvent 增量输出             │
│    * Provider 协议：stream(context) -> Iterator[Event] │
│    * 具体 Provider 实现（Anthropic）                   │
└─────────────────────────────────────────────────────┘
```

## 设计原则

1. **依赖方向正确**：上层依赖下层，下层不依赖上层。`llm` 不依赖 `agent`，`agent` 不依赖 `cli`。
2. **事件驱动解耦**：核心 loop 只发事件，UI（cli）只订阅事件渲染。loop 完全不感知 UI。
3. **Provider 抽象**：切换 LLM 提供商不需要改上层代码。
4. **最小可行**：每个阶段只实现最小可运行子集，不提前做抽象。

## 包依赖对比（Pi → Py-Pi）

| Pi (TypeScript) | Py-Pi (Python) | 职责 |
|-----------------|-----------------|------|
| `packages/ai` | `llm/` | LLM 抽象与 provider |
| `packages/agent` | `agent/` | 核心 loop 与会话 |
| `packages/coding-agent/src/core/tools` | `tools/` | 内置工具实现 |
| `packages/coding-agent/src/modes` | `cli/` | CLI 入口与运行模式 |

## 一次用户提问的完整流程

```
用户输入 → cli (解析参数)
       → AgentSession (组装 context 和工具)
       → run_agent_loop (agent/loop.py)
           │
           ├─> 调用 llm provider.stream() → 产出增量事件 → cli 渲染
           ├─> 提取 tool calls → 调用 tools.execute()
           ├─> tool result 转为 toolResult 消息 → 追加回 context
           └─> 循环直到无 tool calls
       → cli 输出最终结果
```
