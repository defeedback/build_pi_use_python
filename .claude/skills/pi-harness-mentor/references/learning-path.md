# 学习路径：从读懂 pi 到用 Python 复现（Stage 0 → 6）

> 每阶段固定节奏：**读 → 写 → 跑 → 查**。源码路径均相对于 `pi/`，Python 实现放在 `py-pi/`。

---

## Stage 0 · 总体认知（0.5 天）

**目标**：建立全局图景——pi 的分层架构，以及"一次用户提问"在系统里的完整旅程。

**阅读清单**
- `packages/coding-agent/src/main.ts`（入口分发）
- `packages/coding-agent/src/core/agent-session.ts`（装配总览，先只看结构）
- `packages/agent/src/agent-loop.ts` 的 `runLoop()`（只读主干，不追细节）

**导读问题**
1. pi 的 6 个包各自的边界在哪里？哪些包是"与 UI 无关"的？
2. 一个 user 消息进入后，依次经过哪些层，最后 assistant 文本如何到达终端？

**Python 实现任务**
- 创建 `py-pi/` 项目骨架（uv 管理）：`pyproject.toml` + 目录 `llm/ agent/ tools/ cli/ tests/`，每个目录放一个写清楚职责 docstring 的 `__init__.py`。
- 写 `docs/architecture.md`：用一张图 + 一段话描述你要实现的四层及依赖方向。

**验收 checkpoint**
- [ ] 能不看资料画出 pi 的包依赖图，并说明 `pi-agent-core` 为什么不依赖 `pi-tui`
- [ ] 能按顺序复述一次 turn 的旅程（入口 → 会话装配 → loop → provider → 工具 → 事件 → UI）
- [ ] `py-pi` 骨架可 `import`，`pytest` 能跑通一个空测试

---

## Stage 1 · LLM 抽象层（1-2 天）

**目标**：实现 pi-ai 的核心思想——统一消息模型 + 统一流式事件，先只接一家 provider。

**阅读清单**
- `packages/ai/src/types.ts`（`Context` / `AssistantMessage` / `ToolCall` / `ToolResultMessage`）
- `packages/ai/src/providers/anthropic.ts` + `packages/ai/src/api/anthropic-messages.ts`（或选 openai-completions 对应文件，取决于你手头的 API key）
- 重点看：统一 `Context` 如何翻译成 provider 协议、SSE 流如何解析成统一增量事件

**导读问题**
1. 为什么 pi 把"协议翻译"（`api/`）和"provider 定义"（`providers/`）分成两层？
2. `AssistantMessageEvent` 有哪几类增量事件？tool call 的参数是完整下发还是分片下发？

**Python 实现任务**
- `llm/types.py`：dataclass / TypedDict 定义 `Message`（user / assistant / toolResult）、`ToolCall`、`Context`（system_prompt + messages + tools）。
- `llm/events.py`：`AssistantEvent` 增量事件（text_delta / toolcall_delta / done / error）。
- `llm/base.py`：`Provider` 协议类，核心方法 `stream(context) -> Iterator[AssistantEvent]`。
- `llm/anthropic.py`（或 `openai_compatible.py`）：实现一个 provider，真实 API 调通流式返回。
- `tests/test_llm.py`：用录制好的假 SSE 数据测试事件解析（不打真实 API）。

**进阶（可选）**：再接第二家 provider，体会"加一家只需翻译协议"的设计收益。

**验收 checkpoint**
- [ ] 同一段对话上下文，不改上层代码即可切换 provider（若只接一家，则接口上保证可切换）
- [ ] 流式事件能增量拼出完整 assistant 消息（含 tool call 参数分片拼接）
- [ ] 单测覆盖：text 流、tool call 流、错误流三种情况

---

## Stage 2 · 工具系统（1-2 天）

**目标**：实现 `AgentTool` 抽象和最小工具集，让模型能调用工具。

**阅读清单**
- `packages/agent/src/types.ts` 的 `AgentTool` 接口（参数 schema、`execute(toolCallId, params, signal, onUpdate)`、`executionMode`）
- `packages/coding-agent/src/core/tools/read.ts`（完整工具范例）
- `packages/coding-agent/src/core/tools/bash.ts` + `core/bash-executor.ts`（子进程管理）
- `packages/coding-agent/src/core/tools/edit.ts`（重点：为什么用"精确字符串替换"而不是行号/重写全文）
- `packages/coding-agent/src/core/tools/truncate.ts`（输出截断策略）

**导读问题**
1. 工具的参数 schema 是给谁看的？（提示：不只是校验）
2. `edit` 工具的 old_string 不唯一时 pi 怎么处理？为什么？
3. 为什么 bash 输出要截断？截断策略是什么？

**Python 实现任务**
- `tools/base.py`：`Tool` 基类（name / description / params_schema(Pydantic 或 JSON Schema dict) / `execute(**params) -> ToolResult`）。
- 实现四个工具：`read_file`、`bash`、`edit_file`（精确字符串替换 + 不唯一时报错）、`write_file`。
- `tools/registry.py`：工具注册表，能导出"给 LLM 看的工具描述列表"。
- `tests/test_tools.py`：每个工具的正常 + 异常路径（文件不存在、edit 不唯一、bash 超时截断）。

**进阶（可选）**：加 `grep` / `ls`；给 bash 加超时与输出大小双限制。

**验收 checkpoint**
- [ ] 工具描述（name+description+schema）能直接喂给 Stage 1 的 provider 并被模型正确调用
- [ ] `edit_file` 行为与 pi 一致：精确匹配、多处匹配报错、未匹配报错
- [ ] bash 有超时控制和输出截断，异常输出进 stderr 字段

---

## Stage 3 · Agent Loop 核心（2-3 天，本路径最关键阶段）

**目标**：用 Python 复刻 `runLoop()`——harness 的心脏。

**阅读清单**
- `packages/agent/src/agent-loop.ts` 全文精读（这次逐行读）：`runLoop()`、`streamAssistantResponse()`、`executeToolCalls()`、`createToolResultMessage`
- `packages/agent/src/agent.ts` 的 `Agent` 类（状态机、事件订阅、消息排队）
- `packages/coding-agent/test/agent-loop.test.ts`（看 pi 自己怎么测 loop）

**导读问题**
1. loop 的终止条件有哪些？（无 tool call、aborted、error、max turns？）
2. tool result 以什么"角色"回到上下文？为什么不是 user 角色？
3. 事件流里 UI 需要知道哪些时刻？loop 为什么只发事件而不直接碰 UI？
4. 并行执行工具与顺序执行的取舍是什么？哪些工具不该并行？

**Python 实现任务**
- `agent/events.py`：事件类型（agent_start / message_update / tool_execution_start / tool_execution_end / turn_end / agent_end）。
- `agent/loop.py`：`run_agent_loop(context, provider, tools, emit, max_turns)`——忠实复刻 runLoop 主干：
  流式取 assistant 消息 → 提取 tool calls → 执行（先顺序即可）→ toolResult 追加回 context → 循环。
- `agent/agent.py`：`Agent` 类封装状态（idle/running）、事件订阅接口、用户消息排队。
- `tests/test_loop.py`：用「脚本化假 provider」（按预定序列吐出 text/tool_call）驱动 loop，断言：工具被调用的顺序、context.messages 的最终形态、事件序列、终止条件。

**进阶（可选）**：工具并行执行 + `execution_mode` 标记；abort 信号（Ctrl+C 打断）。

**验收 checkpoint**
- [ ] 一个"用户让 agent 读文件并总结"的完整 turn 能端到端跑通（真 provider 或假 provider 均可）
- [ ] context 中消息序列严格为 user → assistant(tool_calls) → toolResult(s) → assistant(最终文本)
- [ ] 事件流完整且顺序正确；UI 层（哪怕是 print）只消费事件、不被 loop 直接调用
- [ ] 死循环保护：max_turns 生效

---

## Stage 4 · 上下文与会话管理（1-2 天）

**目标**：会话持久化（JSONL）、system prompt 组装、历史压缩。

**阅读清单**
- `packages/agent/src/harness/session/session.ts` + `jsonl-storage.ts`（JSONL 树形持久化）
- `packages/agent/src/harness/system-prompt.ts` + `packages/coding-agent/src/core/system-prompt.ts`（system prompt 如何组装）
- `packages/agent/src/harness/compaction/compaction.ts`（`compact()`：摘要替换历史）
- `packages/coding-agent/src/core/session-manager.ts`（会话版本化与分支，了解即可）

**导读问题**
1. JSONL 里每行是什么？树形结构（分支）靠什么字段维系？
2. compaction 时，摘要消息放在什么位置、原始历史如何处理？
3. system prompt 由哪几部分组成？为什么 skills 用 XML 块注入？

**Python 实现任务**
- `agent/session.py`：`Session` 类——追加消息到 JSONL、从 JSONL 重建 context、按 id 链支持简单分支。
- `agent/system_prompt.py`：模板组装（角色说明 + 工具使用规约 + 环境信息）。
- `agent/compaction.py`：`compact(context, provider)`——超阈值时序列化旧消息 → LLM 生成摘要 → 用摘要消息替换。
- `tests/test_session.py`：写盘→重载后 context 完全一致；compaction 后消息数减少且摘要含关键信息（用假 provider 断言调用参数）。

**进阶（可选）**：token 计数触发自动 compaction；分支切换命令。

**验收 checkpoint**
- [ ] 中断后重启能从 JSONL 恢复会话继续对话
- [ ] compaction 后 context 变短、且 loop 能基于摘要正常继续
- [ ] system prompt 组装逻辑与 pi 的结构对应得上（能逐段说出出处）

---

## Stage 5 · CLI 与事件流（1-2 天）

**目标**：两种模式——print（一次性输出/管道友好）和 interactive（REPL），UI 只消费事件。

**阅读清单**
- `packages/coding-agent/src/modes/print-mode.ts`（print 模式如何订阅事件流输出）
- `packages/coding-agent/src/modes/interactive/interactive-mode.ts`（交互模式主结构，组件细节可略过）
- `packages/coding-agent/src/cli.ts` + `cli/args.ts`（参数解析与模式分发）

**导读问题**
1. print 模式和 interactive 模式订阅的事件有何不同？（print 为什么通常只关心 text_delta 和最终结果）
2. 交互模式中，用户在 agent 运行时输入的消息去哪了？（回看 Agent 类的排队机制）

**Python 实现任务**
- `cli/main.py`：入口（argparse/typer），子命令或参数区分 `--print` 与默认交互模式。
- `cli/print_mode.py`：订阅事件，纯文本增量输出到 stdout，退出码反映 error。
- `cli/repl.py`：交互循环——输入 prompt → 启动 loop → 事件渲染（流式 text、工具调用摘要行）→ 回到输入；支持 `/exit`。
- 管道验证：`echo "总结 README" | python -m cli.main --print` 可用。

**进阶（可选）**：rich/textual 美化工具调用展示；`--resume` 恢复会话（接 Stage 4）。

**验收 checkpoint**
- [ ] print 模式可管道使用，stdout 只有模型输出（日志走 stderr）
- [ ] REPL 中能多轮对话，且 agent 运行期间输入不会丢（排队或拒收，行为明确）
- [ ] 两种模式复用同一个 Agent/loop，无逻辑分叉

---

## Stage 6 · 扩展机制（进阶，1-2 天）

**目标**：让 harness 可被外部代码扩展——自定义工具、命令、provider；理解 settings 分层。

**阅读清单**
- `packages/coding-agent/src/core/extensions/types.ts` + `loader.ts`（Extension 接口与加载机制）
- `packages/coding-agent/examples/extensions/`（官方示例）
- `packages/coding-agent/src/core/settings-manager.ts`（全局/项目两级设置合并）
- `packages/coding-agent/src/core/skills.ts`（SKILL.md 扫描与注入）

**导读问题**
1. pi 的扩展在什么时候被加载？能注册哪几类东西？
2. 项目级设置如何覆盖全局设置？合并策略是什么？
3. skills 与 extensions 的职责差异是什么？

**Python 实现任务**
- `ext/loader.py`：从 `~/.py-pi/extensions/` 和项目 `.py-pi/extensions/` 加载 Python 模块（importlib），约定入口函数 `register(ctx)`。
- `ext/context.py`：扩展上下文对象——`register_tool()` / `register_command()` / `register_provider()`。
- `ext/settings.py`：两级 settings 合并（项目覆盖全局）。
- 写一个示例扩展：注册一个自定义工具（如 `git_status`）和一个斜杠命令。

**验收 checkpoint**
- [ ] 不改 harness 源码，仅放一个新文件到扩展目录即可新增工具并被模型调用
- [ ] 项目级设置能覆盖全局同名设置
- [ ] 能讲清 pi 用 jiti 动态加载 TS 与你用 importlib 加载 py 的同构之处

---

## 完成标志（毕业标准）

1. `py-pi` 能完成真实任务：例如"读取某个目录的代码并写一份结构说明"——多轮 tool calling 全链路真实跑通。
2. 能对陌生人讲清 pi 的四层架构与 runLoop 每一行的作用。
3. 能说出至少 5 处"pi 这么设计的原因"以及"我的实现与它的差异及理由"。
