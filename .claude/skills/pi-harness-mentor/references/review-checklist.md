# 阶段检查 Rubric（模式四专用）

> 使用方法：用户说"检查第 N 阶段"时，逐条核对下表。每条给出 ✅ / ⚠️ / ❌ 判定与依据（引用用户代码位置 + pi 源码对照位置）。
> 判定标准：✅ 行为与 pi 一致或合理等价；⚠️ 能跑但偏离 pi 的设计意图；❌ 行为错误或缺失，阻断进入下一阶段。

## 通用检查项（每阶段都查）

| # | 检查项 | 判定要点 |
|---|---|---|
| G1 | 测试存在且真实通过 | 跑 `pytest`，不许有 skip 掉的验收测试 |
| G2 | 分层依赖方向正确 | `llm/` 不依赖 `agent/`；`agent/` 不依赖 `cli/`；违反即 ❌（对照 pi：pi-agent-core 不依赖 pi-tui） |
| G3 | 无"抄近路"实现 | 如用硬编码假数据冒充真实行为、把 loop 逻辑写进 CLI 层 |
| G4 | 概念命名对齐 | 关键概念（Context/ToolCall/ToolResult/Event）命名与 pi 术语可映射，避免自创易混名词 |

## Stage 0 · 总体认知

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 0.1 | 口述包依赖图正确，6 个包职责说清 | `module-map.md` 顶层表 |
| 0.2 | 口述一次 turn 的完整旅程无断层 | `coding-agent/src/main.ts` → `core/agent-session.ts` → `agent/src/agent-loop.ts` |
| 0.3 | `py-pi` 骨架四层目录 + 可运行 pytest | — |

## Stage 1 · LLM 抽象层

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 1.1 | `Context` 含 system_prompt / messages / tools 三部分 | `ai/src/types.ts` 的 `Context` |
| 1.2 | 消息角色区分 user / assistant / toolResult，toolResult 独立成消息 | `ai/src/types.ts`、`agent-loop.ts` 的 `createToolResultMessage` |
| 1.3 | 流式输出为统一增量事件，而非 provider 原生 chunk | `ai/src/api/anthropic-messages.ts` 的事件产出 |
| 1.4 | tool call 参数分片能正确拼接成完整 JSON | 同上（toolcall_delta 累积逻辑） |
| 1.5 | provider 切换不需改动上层调用代码 | `ai/src/models.ts` 的 `createProvider` 设计 |
| 1.6 | 单测用假 SSE 数据，不打真实 API | `ai/test/` 的做法 |

**常见 ❌**：把 Anthropic 的消息格式直接当内部格式用（丧失抽象层意义）；事件流做成"攒完整再返回"（丢失流式）。

## Stage 2 · 工具系统

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 2.1 | 工具有 name / description / 参数 schema，且 schema 会传给 LLM | `agent/src/types.ts` 的 `AgentTool` |
| 2.2 | edit 用精确字符串替换；多处匹配报错而非取第一个 | `core/tools/edit.ts` |
| 2.3 | bash 有超时 + 输出截断 | `core/bash-executor.ts`、`core/tools/truncate.ts` |
| 2.4 | 工具错误以结构化结果返回（is_error/错误文本），不抛裸异常进 loop | `agent-loop.ts` 的 `executePreparedToolCall` 错误处理 |
| 2.5 | 注册表能导出"给模型看的工具列表"，与实际可执行工具一致 | `core/tools/index.ts` 的 `createCodingTools` |

**常见 ❌**：edit 用行号定位或全文重写；工具异常直接 raise 导致 loop 崩溃。

## Stage 3 · Agent Loop（重点阶段，逐行对照）

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 3.1 | 循环主干：stream → 提取 toolCall → 执行 → toolResult 回写 → 继续 | `agent-loop.ts` 的 `runLoop()` |
| 3.2 | 终止条件完整：无 tool call / error / aborted / max_turns | 同上的 stopReason 分支 |
| 3.3 | toolResult 消息角色正确，且包含 tool_call_id 关联 | `createToolResultMessage` |
| 3.4 | 多 tool call 全部被处理（不漏），结果全部回写 | `executeToolCalls` |
| 3.5 | 事件序列完整且顺序正确（agent_start → message_* → tool_execution_* → turn_end → agent_end） | `agent-loop.ts` 事件发射点 |
| 3.6 | loop 通过 emit 回调/队列发事件，不直接 import UI | pi 的 loop 与 pi-tui 解耦设计 |
| 3.7 | 用脚本化假 provider 测试：断言消息最终形态 + 事件序列 | `coding-agent/test/agent-loop.test.ts` |
| 3.8 | Agent 类有明确状态（idle/running），运行中收到新消息有明确策略（排队/拒收） | `agent/src/agent.ts` |

**行为一致性测试（必做）**：输入"读 pyproject.toml 并告诉我项目名"——对照 pi 的 loop 会产生的消息序列与事件序列，用户的实现应产出同构序列。

**常见 ❌**：toolResult 用 user 角色拼装且不带 id 关联；事件在 loop 结束后一次性发出；循环里重新创建 context 导致历史丢失。

## Stage 4 · 上下文与会话

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 4.1 | JSONL 每行一条消息记录，含 id / parent_id 链 | `harness/session/jsonl-storage.ts` |
| 4.2 | 重载后 context 与写盘前完全一致（字段级相等） | `session.ts` 的重建逻辑 |
| 4.3 | system prompt 分段组装，结构可解释 | `harness/system-prompt.ts`、`core/system-prompt.ts` |
| 4.4 | compaction 用一次额外 LLM 调用生成摘要，摘要替换旧历史且 loop 可继续 | `harness/compaction/compaction.ts` 的 `compact()` |
| 4.5 | compaction 不丢"未完成的任务状态"（摘要 prompt 里有此要求） | 同上，序列化与摘要 prompt 设计 |

**常见 ❌**：compaction 直接丢弃历史不留摘要；JSONL 存的是格式化文本而非结构化消息，无法精确重建。

## Stage 5 · CLI 与事件流

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 5.1 | print 模式 stdout 只含模型输出，可管道组合 | `modes/print-mode.ts` |
| 5.2 | REPL 多轮对话 context 持续累积 | `modes/interactive/interactive-mode.ts` |
| 5.3 | 两种模式共享同一 Agent/loop，仅事件消费者不同 | pi 的模式分发设计 |
| 5.4 | 退出码/错误输出语义正确（error → 非 0，日志 → stderr） | `cli.ts` / print-mode |

## Stage 6 · 扩展机制

| # | 检查项 | pi 源码对照 |
|---|---|---|
| 6.1 | 扩展无需改 harness 源码即可注册新工具并被模型调用 | `core/extensions/loader.ts`、`examples/extensions/` |
| 6.2 | 全局/项目两级设置，项目覆盖全局 | `core/settings-manager.ts` |
| 6.3 | 扩展加载时机明确（会话装配前），失败有降级 | `loader.ts` 的错误处理 |
| 6.4 | 能口述 pi 的 jiti 动态加载与自身 importlib 方案的同构与差异 | — |

## 反馈输出模板

```markdown
## 第 N 阶段检查报告

### ✅ 已达标
| 项 | 说明 |

### ⚠️ 可改进
| 项 | 问题 | pi 的做法（文件） | 建议 |

### ❌ 必须修复
| 项 | 问题定位（你的文件/函数） | 为什么是阻断性 | 修复方向 |

### 行为一致性测试
<同输入下 pi 的行为 vs 你的实现应有的行为>

结论：通过 / 修复 ❌ 项后复检
```
