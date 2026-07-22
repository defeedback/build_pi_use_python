# Pi Agent Harness 源码地图

> 所有路径相对于 `E:\build_pi_use_python\pi`。npm monorepo，共 6 个包。

## 顶层结构（packages/）

| 包 | 职责 | 关键路径 |
|---|---|---|
| `packages/ai` | 统一 LLM 抽象层（30+ provider）、模型目录、OAuth | `src/providers/`（每家一个文件）、`src/api/`（协议翻译层）、`src/models.ts` |
| `packages/agent` | 与 UI 无关的 agent 内核 | `src/agent-loop.ts`、`src/agent.ts`、`src/harness/` |
| `packages/tui` | 终端 UI 库（差分渲染、编辑器组件） | `src/tui.ts`、`src/components/` |
| `packages/coding-agent` | CLI 应用层（`pi` 命令）：工具、模式、扩展、设置 | `src/main.ts`、`src/core/`、`src/modes/`、`src/extensions/` |
| `packages/server` | 实验性 server | — |
| `packages/storage/sqlite-node` | 会话 SQLite 存储后端 | — |

Python 复现建议的分层对应：`py-pi/llm/`（≈pi-ai）、`py-pi/agent/`（≈pi-agent-core）、`py-pi/tools/`（≈coding-agent 的 core/tools）、`py-pi/cli/`（≈modes）。

## 1. 核心 agent loop

- 文件：`packages/agent/src/agent-loop.ts`（约 792 行）
- 调用链：`agentLoop()` / `agentLoopContinue()` → `runAgentLoop()` → 核心 `runLoop()`（约 155 行起）
- `runLoop()` 流程（双层 while）：
  1. 注入 steering 消息
  2. `streamAssistantResponse()`：`transformContext` 变换 → `convertToLlm` 转 LLM 消息格式 → 调 `streamFn(model, context, options)`，逐事件写回 partial message
  3. 若 stopReason 为 error/aborted 则结束
  4. 提取 content 中 `type === "toolCall"` 的块 → `executeToolCalls()`（约 411 行，自动选 `executeToolCallsParallel` / `executeToolCallsSequential`）
  5. 结果经 `createToolResultMessage` 变成 `toolResult` 角色消息，push 回 `context.messages`
  6. `prepareNextTurn` 钩子（可换模型/思考级别）→ 进入下一轮，直到无 tool call 且无 follow-up
- 全程发事件流：`agent_start` / `message_start` / `message_update` / `tool_execution_start` / `turn_end` 等，UI 与 loop 完全解耦。
- 上层封装：`packages/agent/src/agent.ts`（`Agent` 类，577 行，状态机 + 事件订阅 + 排队）；完整 harness：`packages/agent/src/harness/agent-harness.ts`。

## 2. 工具系统

- 接口：`packages/agent/src/types.ts`（约 380 行）`AgentTool`：继承 pi-ai 的 `Tool`，加 `label`、`execute(toolCallId, params, signal, onUpdate)`、`executionMode`。参数用 typebox `Type.Object` 定义 schema。
- 执行与回写：`agent-loop.ts` 中 `prepareToolCall` / `executePreparedToolCall` / `createToolResultMessage`。
- 内置工具（`packages/coding-agent/src/core/tools/`）：`read.ts`、`bash.ts`、`edit.ts`（+`edit-diff.ts`）、`write.ts`、`grep.ts`、`find.ts`、`ls.ts`，共 7 个；工厂在 `tools/index.ts`（`createCodingTools` / `createReadOnlyTools`，`ToolName`）。
- 支撑件：`core/bash-executor.ts`（bash 执行器）、`truncate.ts`（输出截断）、`file-mutation-queue.ts`（写操作串行化）。

## 3. LLM provider 抽象（packages/ai）

- 关键设计：每家 provider 只提供一个「流式函数」，把统一 `Context`（systemPrompt + messages + tools）翻译成自家 API 协议，输出统一的增量事件流（`AssistantMessageEvent`：text_delta / toolcall_delta 等）。
- provider 定义：`src/providers/<name>.ts` 调 `createProvider({ id, baseUrl, auth, models, api })`，`api` 指向 `src/api/` 下协议实现（`anthropic-messages.ts`、`openai-completions.ts`、`openai-responses.ts`、`google-generative-ai.ts`、`bedrock-converse-stream.ts` 等）。
- 模型目录：`src/models.ts` + 自动生成的 `src/models.generated.ts`；`src/models-store.ts`。
- 认证：`src/auth/`（api key + OAuth）。CLI 侧组合：`core/model-registry.ts`、`model-resolver.ts`、`model-runtime.ts`、`provider-composer.ts`。

## 4. 上下文 / 会话管理

- 运行期：loop 内即 `context.messages: AgentMessage[]` 数组。
- 持久化：harness 层落盘为 JSONL 树（支持分支）：`packages/agent/src/harness/session/`（`session.ts`、`jsonl-storage.ts`、`jsonl-repo.ts`）；CLI 侧 `core/session-manager.ts`（版本化，CURRENT_SESSION_VERSION=3，树导航/分支）。
- 压缩（compaction）：`packages/agent/src/harness/compaction/compaction.ts`（`compact()` / `prepareCompaction()`：序列化对话 → 一次额外 LLM 调用生成摘要 → 摘要消息替换历史）+ `branch-summarization.ts`；CLI 侧 `core/compaction/`。
- system prompt 组装：`packages/agent/src/harness/system-prompt.ts`（注入 skills 的 XML 块）+ CLI 侧 `core/system-prompt.ts`、`core/prompt-templates.ts`。

## 5. 扩展 / 配置机制

- 扩展：`packages/coding-agent/src/core/extensions/`（`loader.ts` 用 jiti 动态加载 TS 模块；`types.ts` 定义 `Extension` / `ExtensionFactory`，可注册工具、命令、provider、快捷键、UI）。内置扩展在 `src/extensions/`，示例在 `packages/coding-agent/examples/extensions/`。
- 设置：`core/settings-manager.ts`（全局 `~/.pi` + 项目级 `.pi` 分层合并）；`core/slash-commands.ts`（斜杠命令）；`core/skills.ts`（扫描 SKILL.md、frontmatter 解析、gitignore 感知）。
- 事件总线：`core/event-bus.ts`。

## 6. 入口与 UI

- bin：`packages/coding-agent/src/cli.ts` → `src/main.ts`（`cli/args.ts` 解析参数 → `createAgentSessionServices` → 按模式分发）。
- 三种模式：`src/modes/interactive/interactive-mode.ts`（TUI）、`modes/print-mode.ts`（一次性输出/管道）、`modes/rpc/`（JSON-RPC）。
- 会话装配：`core/agent-session.ts` + `agent-session-runtime.ts` + `agent-session-services.ts` + `core/sdk.ts`（对外 `createAgentSession`）。

## 7. 测试组织

- 各包 `test/` 目录，Node 内置测试器，命名 `*.test.ts`。
- 按特性一一对应：`packages/coding-agent/test/agent-loop.test.ts`、`agent-session-*.test.ts`（compaction、branching、retry、concurrent 等）；`packages/ai/test/` 按 provider/行为命名。
- 根目录 `test.sh` / `npm test`（`--workspaces`）。

## 推荐阅读顺序

1. `packages/agent/src/agent-loop.ts`（核心循环）
2. `packages/agent/src/types.ts`（AgentTool / 消息类型）
3. `packages/agent/src/agent.ts`（Agent 类状态机）
4. `packages/coding-agent/src/core/tools/read.ts`（一个完整工具范例）
5. `packages/ai/src/providers/anthropic.ts` + `packages/ai/src/api/anthropic-messages.ts`（provider 抽象）
6. `packages/coding-agent/src/main.ts` + `core/agent-session.ts`（装配全貌）
