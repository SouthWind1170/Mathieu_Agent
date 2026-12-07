# Mathieu Agent 架构评审

> 评审对象：《Mathieu_Agent_开发计划.md》v1.0（2026-12-07）
> 对照材料：《Agent从零开发指南.md》
> 评审日期：2026-12-07 ｜ 范围：v0.1（W0–W8）的架构与计划一致性

---

## 0. 总判断

**骨架是对的，接缝没定。**

分层、依赖方向、契约优先、探针验收——这四件事构成了一个正确的框架骨架，比市面上大多数"先写个 ReAct 循环再往上糊"的项目强一个量级。问题不在"分层想法"，集中在三处：

1. **装配权没有归属**（registry 在层图里不存在，而它决定谁能 import 谁）；
2. **契约层的纯净度没有边界**（`ToolContext` 里塞了审批客户端和工作区，但 contracts 被规定为零依赖）；
3. **缺少事件流契约**（CLI / HTTP / 评测器本质是同一个东西的三个渲染器，现在被当成三种通道各写一遍）。

再加上一批会在 W4–W6 集中爆发的契约缺口（token 估算、artifact 与沙箱、exec 沙箱名不副实）。计划层面的错误则集中在**里程碑依赖倒置**和**两个"不可砍"里程碑的工时恰好最紧**。

| 维度 | 评分（5 分制） | 说明 |
|---|---|---|
| 分层与依赖方向 | 4.5 | 思路正确，图与实际 import 需求不符（见 3.4） |
| 扩展点设计 | 4.0 | 6 个扩展点选得准，但只有 2 个在 v0.1 有第二实现 |
| 契约完备性 | 2.5 | 缺事件流、token 计数、钩子三项；`ToolContext` 边界未定 |
| 安全设计 | 2.5 | 路径沙箱正确；exec 沙箱是承诺过度（见 4.3） |
| 可验证性 | 4.5 | fake provider + 契约测试 + 探针，这套是硬资产 |
| 计划一致性 | 3.0 | 探针编号、W4 DoD 依赖 W6、Store 悬空 |
| 工时可信度 | 2.5 | 合计 110h，实际约 129h（见 5.4） |

**一句话结论**：W0–W3 可以原样开工；**W4 动工之前必须先定下第 8 节的 6 个决定**，否则 W5 的探针一和 W6 的评测基线都会返工。

---

## 1. 架构还原：这个系统到底是什么形状

### 1.1 正确的依赖图（是 DAG，不是栈）

计划 3.1 画的是"栈"：`interfaces → app → core → contracts`，实现位于底部并用一个 `▲` 指回 contracts。这张图漏掉了**装配边**——`app` 必须 import `providers / tools / runtime / memory / obs` 才能实例化它们，而这几块被画在 app 的下方。于是"箭头只能向上"这句话和实际必须存在的边直接冲突。

真实形状是"树 + 依赖倒置"：

```
                        interfaces/cli.py
                               │
                app.py  ← 装配根（唯一允许看见所有实现的地方）
        ┌────────┬────────┬────────┬────────┬────────┐
        ▼        ▼        ▼        ▼        ▼        ▼
  providers/  tools/  runtime/  memory/   obs/   registry/
        └────────┴────────┴────────┴────────┴────────┘
                               │  只向下依赖
                               ▼
                          contracts/        ← 零内部依赖
                               ▲
                               │
                             core/           ← 只 import contracts
```

规则应该改写成两句，而不是"箭头只能向上"：

1. **实现只向下依赖 contracts**；`core` 同样只依赖 contracts。
2. **跨层的装配边只允许从 `app` 出发**（这是唯一的例外，且必须是唯一一个）。

### 1.2 一次 run 的真实时序

```
cli.run(task)
└─ app.build(config) → AgentLoop(provider, registry, policy, runtime, trace, compactor)
   └─ while not stop:
      1. ctx   = context.assemble(history, budget)        # 需要"事前"token 估算
      2. tools = policy.visible(registry.tools)           # 按风险/阶段裁剪
      3. msgs  = hooks.before_model(ctx, tools)
      4. resp  = provider.chat(msgs, tools)
      5. hooks.after_model(resp);  state.record(resp.usage);  trace.step(...)
      6. if resp.tool_calls:
           ├─ 并发执行每个 call:
           │    policy.decide(risk) → allow / ask / deny
           │    ask → approval.request()                   # CLI 渲染 / eval 自动
           │    runtime.execute(tool, args, timeout)
           │      ├─ sandbox.check(paths)                  # 只对 fs 类工具有效
           │      ├─ tool.execute()                        # 阻塞调用走 to_thread
           │      └─ truncate → artifact                   # 超限落盘，回填路径
           │    trace.tool(...)
           └─ 结果作为 tool 消息回灌
      7. state.update(steps, tokens, cost);  stop_check()
```

对照 3.2 的目录，这个时序里有 **4 个盒子没有主人**：token 估算、artifact 目录、价格表、系统提示。见第 4 节。

### 1.3 六个扩展点，只有两个被"第二实现"验证过

计划自己在第 4 章说"三次法则"，在 W1 说"只定义三个契约，其余等有第二个实现再说"。把这条原则套回 v0.1 的实际实现数：

| 扩展点 | 契约 | v0.1 实现数 | 是否被重复实现验证 | 结论 |
|---|---|---|---|---|
| 工具 | `Tool` | 5 | ✅ | 契约可信 |
| 模型 | `ModelProvider` | 2（openai_compat + fake） | ✅ | 契约可信 |
| 通道 | `Channel` | 1（CLI） | ❌（靠 P3 探针补） | 可接受，但见 3.5 |
| 记忆-压缩 | `Compactor` | 2（window + summarize） | ✅ | 契约可信 |
| 记忆-存储 | `Store` | 1（sqlite），**0 个消费者** | ❌ | 悬空，见 4.5 |
| 策略 | `Policy` | 1 | ❌ | 无探针，见 5.5 |
| 钩子 | **无契约** | 0 | — | 缺口，见 3.3 |

**这是全篇最有价值的一条自查**：按你自己的原则，6 个契约里有 3 个在 v0.1 属于"猜的"。要么给它们补探针（很便宜），要么把它们推迟到 v0.2（`Store` 应该推迟）。

---

## 2. 做对了什么（不要改）

1. **契约层单向依赖 + import-linter 进 CI**。这是把架构意图变成物理约束的唯一可靠办法，比任何文档都硬。
2. **先纵向切片（W2）**。"即使后面全部延期，这个切片本身也有价值"——这句话是整个计划最健康的地方。
3. **`fake` provider 让 e2e 零网络**。CI 的确定性完全建立在这一个文件上，性价比最高。
4. **具体先于抽象**：W2 先写 `trace_jsonl`，W6 才抽 `TraceSink`；W4 先写滑动窗口，再谈检索。顺序正确。
5. **截断/审批/沙箱放在 runtime 而不是工具里**。职责边界正确，工具作者不需要考虑上下文预算。
6. **探针是可度量的验收**。"≤30 分钟、core 零改动"比"架构良好"有用一百倍。
7. **非目标清单 + ADR**。防范围蔓延的效果，取决于这份清单被读的频率。

---

## 3. 结构缺陷（P0：W0/W1 就要定，否则 W5 返工）

### 3.1 registry 没有层位——"装饰器注册"会直接破坏依赖规则

计划 3.2 放了 `registry/`，但 3.1 的层图和 3.3 的职责表都没有给它任何依赖规则。而 W5 要求**装饰器注册 + entry points 发现**，这带来两个必然的 import：

- 工具模块写 `@register_tool` → 工具 import registry → 违反"tools 只允许 import contracts"；
- entry points 发现要 import 第三方包 → 必须在装配层，不能在下面。

两种解法：

| 方案 | 做法 | 代价 |
|---|---|---|
| A（推荐）**被动容器** | `registry` 退化为纯数据结构（dict + 查询），放在 contracts 旁边；`app` 负责 import 内置工具并 `register(instance)`；entry points 发现放在 `app/discovery.py` | 内置工具需要 app 显式列一遍（多 5 行） |
| B 反射式 | registry 自己去 import 内置包 | registry 必须位于 app 之下、tools 之上，层数变多，且 import 顺序敏感 |

选 A。它同时满足"入口只有一条"（避免装饰器和 entry points 两套注册机制并存——两套机制是 bug 温床）。

### 3.2 contracts 的纯净度边界：`ToolContext` 需要 5 个窄 Protocol

计划 4.1 规定 `ToolContext` 含"工作区、会话、取消信号、日志、审批客户端"。但 contracts 被规定"零内部依赖"。如果 `ApprovalClient` 定义在 `runtime/approval.py`，contracts 就得反向 import —— 违规。如果 contracts 里放一份、runtime 里再放一份 —— 两份定义必然漂移。

正确做法：**在 contracts 里定义"能做什么"，而不是"谁来做"**：

```python
class Workspace(Protocol):
    root: Path
    def resolve_in_workspace(self, p: str) -> Path: ...
class Approver(Protocol):
    async def request(self, req: ApprovalRequest) -> ApprovalDecision: ...
class Canceller(Protocol):
    @property
    def cancelled(self) -> bool: ...
class EventSink(Protocol):
    def emit(self, ev: AgentEvent) -> None: ...
class Clock(Protocol):                      # 让"耗时"和"超时"可测
    def now(self) -> float: ...
```

`ToolContext` 只依赖这 5 个 Protocol + `Logger`。这让工具可以用 10 行假对象做单测，而不需要启动审批网关——**这是"可测试性"的真正来源**。

### 3.3 钩子链没有契约

扩展点 6（中间件钩子）在 3.2 的 contracts 目录里**没有对应文件**，`contracts/` 只有 message / model / tool / memory / policy / trace / channel。后果：

- 钩子签名如果定义在 `core/`，第三方插件无法 import（core 在下层）；
- 没有 `Hook` 契约，钩子的执行顺序、异常语义（是否吞异常）、"before_tool 改参数"是否合法，全部无定义。

补 `contracts/hooks.py`，并在 W5 就写死"钩子异常 = 记 trace 并继续，不上升为 run 失败"这类语义。

### 3.4 import-linter 要按 DAG 写，不能只写一条 layers

如果照 3.1 的字面意思只写一条 `layers = [interfaces, app, core, contracts]`，`app → providers` 这条必须存在的装配边会被判违规。正确配置是三条契约：

```toml
# 1) 主链：越往上越"外层"，只能依赖下面
[[tool.importlinter.contracts]]
name = "分层"
type = "layers"
layers = ["mathieu_agent.interfaces", "mathieu_agent.app",
          "mathieu_agent.core", "mathieu_agent.contracts"]

# 2) 实现之间互不依赖（providers/tools/runtime/memory/obs 是兄弟，不是链条）
[[tool.importlinter.contracts]]
name = "实现层互相独立"
type = "independence"
modules = ["mathieu_agent.providers", "mathieu_agent.tools",
           "mathieu_agent.runtime", "mathieu_agent.memory", "mathieu_agent.obs"]

# 3) 实现层不许反向依赖 core / app / interfaces
[[tool.importlinter.contracts]]
name = "实现只依赖契约"
type = "forbidden"
source_modules = ["mathieu_agent.providers", "mathieu_agent.tools",
                  "mathieu_agent.runtime", "mathieu_agent.memory", "mathieu_agent.obs"]
forbidden_modules = ["mathieu_agent.core", "mathieu_agent.app", "mathieu_agent.interfaces"]
```

第 2 条容易被忽略但很重要：`tools` import `runtime`（比如调沙箱工具函数）是最常见的静默腐化。

### 3.5 缺一个事件流契约——这是全篇最高杠杆的补丁

LLM 应用的三种"通道"——CLI、HTTP/SSE、评测器——对内核的诉求完全相同：**按顺序订阅每一步发生了什么**。计划把 `Channel` 定义成"接收输入 + 输出事件"的扩展点，方向是对的，但没有把"事件"本身变成契约，于是：

- CLI 在 W2 自己打印（4 分节 `ma run` 打印每一步）；
- HTTP 在 W7 要重新接一遍 SSE 序列化；
- 评测器在 W6 要再抽一遍指标。

结果是同一份"步骤信息"被实现三遍，而 P3 探针（加通道 ≤1 天）变得很贵。

**建议**：W2 就定义 `contracts/events.py`：

```python
AgentEvent = (
    RunStarted | TextDelta | ToolCallStarted | ToolCallFinished
  | ApprovalRequested | ApprovalDecided | ArtifactWritten
  | BudgetWarning | RunFinished | RunFailed
)
```

核心循环只做 `sink.emit(...)`（约 30 行），CLI / SSE / eval 全变成 renderer。收益：
- P3 探针从"1 天"降到"2 小时"；
- 评测器直接消费事件流，指标不用二次解析日志；
- 审批从"CLI 里弹 input()"变成"渲染器回应 `ApprovalRequested`"，eval 模式下自动批准也就自然了（计划 5.2 提到的"可注入的自动批准"）。

⚠️ 与 9.2 的健康指标冲突：加事件后 core 会到 650 行左右。**建议把 600 改成 700，或者把"类型定义"从 core 行数里排除**。不要为了指标压缩可读性——LOC 是警报器，不是目标。

---

## 4. 契约缺口（W4–W6 会集中爆发）

### 4.1 "context 预算分配"需要事前估算，但契约里只有事后 usage

计划把预算写成四段配额（系统提示 / 工具定义 / 历史 / 工具结果），在**发请求之前**分配。这要求"给一段消息估算 token"。而 `ModelProvider` 契约只定义了 `chat / stream`，没有任何计数能力。三个后果：

- 配额分配只能靠 `len(text)/4` 的粗糙启发式；
- 中文和代码的偏差会到 2 倍，压缩阈值（窗口 40%）实际上不可控；
- 金额预算（RunState 四重预算之一）需要 `用量 × 单价`，而**配置里没有价格字段**。

**建议契约定型**：

```python
class Usage(BaseModel):
    input: int; output: int; cached_input: int = 0

class TokenCounter(Protocol):
    def estimate(self, msgs: list[Message], tools: list[ToolSpec]) -> int: ...

# ChatResponse 增加 usage；provider 负责填真实值
# 配置增加 [model.pricing] input / output / cached（每百万 token）
```

规则：**事前用 `estimate` 装配上下文，事后用 `usage` 记账与熔断**。两者绝不混用——混用是"预算永远算不准"的根因。

### 4.2 artifact 与 sandbox 是一个设计，不是两个

计划说了三件互相冲突的事：

1. 超长工具结果"完整内容落盘为 artifact，上下文只留摘要和路径"（4.1 第 3 条）；
2. 沙箱 `allow_outside = false`，`workspace = ${CWD}`（3.4）；
3. 工具结果截断由 runtime 统一做（3.3）。

冲突在于：如果 artifact 落在工作区外，模型拿到路径也读不回来（沙箱拒绝）——截断等于丢数据；如果落在工作区内，它会污染用户的目录、被 `list_dir` 看见、被 git 误提交，而且**模型可能把自己的历史输出当成新证据再读一遍**，形成上下文回环。

**建议约定**（写进 W2，别等 W4）：

```
<workspace>/.mathieu/artifacts/<run_id>/<call_id>.md
```

- 加入 `.gitignore`；
- `list_dir` 默认跳过 `.` 开头的目录；
- `read_file` 允许读 artifact，但同样受 4000 字符上限 + "用 offset/grep 取细节"的提示；
- artifact 目录**只读**，工具不许写入（写文件仍走 `write_file` + 审批）。

### 4.3 `run_command` 的"沙箱"名不副实——必须改口径

计划 W2 要求"三个工具（含 `run_command`，带沙箱）"，验收是"越界路径被拒绝"，风险表里也写"被动安全：W2 就上沙箱，不做事后补救"。

但**路径校验管不住子进程**。`runtime/sandbox.py` 校验的是参数里的路径字符串，而 `run_command("cd C:\\Windows && ...")` 根本不经过任何路径参数。也就是说，v0.1 的安全承诺是"读文件越界会被拒"，而"执行命令可以做任何事"——这两句话同时成立时，前者是**安全剧场**。

三条路，必须选一条并写进 ADR：

| 选项 | 含义 | 代价 |
|---|---|---|
| A（推荐 v0.1）**诚实降级** | `run_command` 风险固定 `exec`，**不支持 `allow`，永远审批**；文档明写"未做 OS 级隔离，仅审批门控" | 无人值守场景不可用（但 v0.1 本来就是交互式） |
| B 真沙箱 | Windows Job Object + 受限令牌，或 WSL/容器 | 至少 +3 天，建议 v0.2 |
| C 砍掉 | v0.1 只做 fs 三件套 | 失去 P0 目标里"执行命令"的代表性 |

另外 W2 的路径校验在 Windows 上要过的边角用例（建议直接写成测试清单）：`..` 解析后越界、大小写不同的盘符/路径、`\\?\` 前缀、UNC 路径、目录联接（junction / symlink，`st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT`）、8.3 短名、保留设备名（`CON`/`NUL`/`COM1`）、NTFS 数据流（`a.txt:stream`）。`Path.resolve()` 只覆盖其中一部分。

### 4.4 `stream` 契约在 v0.1 没有消费者

`ModelProvider` 定义 `chat / stream` 两个方法，但 W2/W3 的 CLI 是"打印每一步"（非流式），也没有任何里程碑要求流式渲染。按计划自己的"三次法则"和 W1 的告诫，这就是**无消费者的推测性契约**——而且它比 `Memory` 更危险，因为 provider 作者会以为是必答题，于是两个 provider 各写一套半吊子的流式实现。

**建议**：W1 只定 `chat()`。`stream()` 放到 W7（做 HTTP/SSE 时）或 v0.2，届时由事件流契约（3.5）承接——注意，SSE 通道完全可以在**非流式内核**上工作：流出去的是 `AgentEvent`，不是 `token`。这是把"流式渲染"和"流式推理"解耦的关键，也是 3.5 那个补丁的额外好处。

### 4.5 `Store` / `store_sqlite.py` 是悬空的

- 3.2 的目录里有 `memory/store_sqlite.py`（会话持久化）；
- W4 的任务只有截断 + 摘要 + 保留最近 N 轮，**没有会话持久化**；
- P4（加记忆后端）被推迟到 v0.2；
- `Store` 契约在 v0.1 有 1 个实现、0 个消费者。

同时，"跨进程恢复会话"（`ma run` 之后 `ma resume`）不在任何里程碑，也不在非目标清单里。这是典型的"目录先于需求"。

**建议**：v0.1 明确写成 **单次 run、无会话恢复**（进非目标清单），从树里删掉 `store_sqlite.py` 与 `contracts/memory.py` 里的 `Store`，P4 随 v0.2 一起做。省 4 小时，少一个必然要改的契约。

### 4.6 系统提示没有归属，而这直接卡住 W6 的 DoD

W6 的验收是"对比报告能看出改了 prompt 之后成功率 ±N%"。要实现这个，prompt 必须**有版本、可寻址、被 trace 记录**。但：

- 配置只有 `[agent] name / max_steps / max_tokens`，没有 system prompt；
- 目录里没有 `prompts/`；
- `core/context.py` 负责"上下文组装"，但系统提示的**内容**属于资产，不属于逻辑。

**建议**：

```
prompts/
├─ base.md              # 角色与硬规则（注入防护声明也在这里）
├─ tools/coding.md      # 按 profile 组合
└─ profiles/coding.toml # prompt 版本号 + 工具子集
```

trace 每步记录 `prompt_version`；评测报告按 `prompt_version` 分组对比。没有这一步，W6 的 DoD 无法达成，而它又是你自己定的"不可延期"里程碑。

### 4.7 阻塞工具与 asyncio 边界

计划选定 asyncio（W1 决策），但 5 个内置工具里 `read_file`、`run_command`、`http_fetch` 都是阻塞 IO。如果 `Tool.execute` 定成 `async def` 而工具里直接调 `subprocess.run`，**并行 tool_calls 会退化成串行**——W3 的"延迟降 30~50%"就没了。

两个必定的决策：

- `Tool.execute` 统一 `async`，阻塞实现用 `asyncio.to_thread`，在 `runtime/executor.py` 里统一包一层（工具作者不用管）；
- `run_command` 的取消必须是**杀进程树**（Windows 上 `CREATE_NEW_PROCESS_GROUP` + 杀 job），只管取消 asyncio task 会留下孤儿进程。

### 4.8 风险等级有两处声明，配置能"降低"风险

`ToolSpec` 里有 `RiskLevel`，配置里又有 `[tools.run_command] risk = "exec"`。同一事实两处声明 → 必然漂移；更糟的是**配置可以把一个 `exec` 工具改成 `read`**，从而绕过审批。

**建议**：工具声明的是**风险下限（floor）**，配置只能**上调**不能下调（monotonic override）。W5 只写 20 行代码，就能关掉一个真实的提权路径。

---

## 5. 计划一致性（可直接改的硬伤）

### 5.1 探针编号在三个地方互相矛盾

| 位置 | 说法 |
|---|---|
| 第 6 章 | P2 = 加模型（W8），P3 = 加通道（W7），P4 = 加记忆（v0.2） |
| W8 的 DoD | "**探针四**：接入第二个模型厂商 ≤ 半天" ← 这是 P2 |
| W7 的 DoD | "探针二、三" ← P2 属于 W8，W7 只该有 P3 |

后果不大，但它出现在**验收标准**里——验收标准互相矛盾时，实际效果就是"没人验"。

### 5.2 W4 的 DoD 依赖 W6 的能力（顺序倒置）

W4 DoD 要求"压缩前后成功率下降 < 10%"。而"成功率"的度量需要 golden tasks + runner，那是 W6 的交付物。W4 结束时你**没有能力验证自己的 DoD**。

**改法**（两行）：W4 DoD 改成"手工 5 条任务，压缩前后各跑一次，记录成功率/步数/token 三条数据"；把"±10%"的断言移到 W6，作为基线的第一条对比。

### 5.3 W5 / W6 是"不可砍"的两周，却是工时最紧的两周

按 5 章的任务清单点一遍：

| 周 | 原估 | 清单项数 | 重估 | 依据 |
|---|---|---|---|---|
| W0 | 6h | 6 | 9h | CI 四件套 + 探索脚本 + 2 篇 ADR，新手配置本身就要半天 |
| W5 | 16h | 7 | **24h** | 注册表 4h + TOML 配置 3h + 策略 4h + 审批网关 5h（交互 + 可注入 + 超时）+ 钩子链 3h + 模板/文档 2h + CI 2h |
| W6 | 14h | 5 | **22h** | trace 抽象 4h + 回放命令 3h + 25 条 golden 8h + runner 4h + 对比报告 3h |
| 合计 | 110h | — | **≈129h** | 约 10.7 周 |

这不是苛责估时，而是指出**风险集中点**：计划把"决定成败"和"决定不腐化"的两周，同时安排在了预算最不宽裕的位置。

### 5.4 建议的工时再平衡（保持 9 周不变）

| 动作 | 省时 | 理由 |
|---|---|---|
| entry points 发现 → v0.2 | −4h | 内置插件不需要；探针一也不依赖它 |
| `store_sqlite` + `Store` → v0.2 | −4h | 见 4.5，零消费者 |
| `ma replay` 完整回放 → 只留 JSONL + 文档化的 jq 片段 | −4h | "能还原决策链"用 jq 就够，UI 是 v0.2 |
| `runtime` 的幂等设计 → v0.2 | −2h | v0.1 用"审批 + dry-run"覆盖 |
| `obs/metrics.py` 独立模块 → 并入 eval 报告 | −3h | 指标的唯一消费者就是评测器 |
| **合计** | **−17h** | ≈112h，W5/W6 拿回 16h |

被砍的全部是"v0.1 没有第二个消费者"的东西——和计划自己的三次法则一致。

### 5.5 探针只覆盖 4/6 个扩展点

6 个扩展点里，**策略**和**钩子**没有探针。而这两个恰好是最便宜、最常用的扩展方式（计划自己估 1 小时 / 30 分钟）。建议补两条（各 30 分钟就能验）：

- **P5 加策略**：新增规则"`npm install` 必须审批"，只改配置 + 一个 +10 行函数，core 零改动；
- **P6 加钩子**：写一个 30 行中间件，把工具结果里的邮箱地址脱敏，只新增一个文件。

### 5.6 P2（加模型）有可能"假通过"

计划只实现 `openai_compat`，而 DeepSeek / OpenAI / Kimi / 各类网关的 wire format 高度同构。如果 P2 用"换个 base_url + 换个模型名"来验，它验证的是**配置系统**，不是 **adapter 抽象**——而计划声称它验证的是后者。

**建议**：P2 必须选一个**载荷结构不同**的厂商（例如 Anthropic Messages 风格的 content blocks + `tool_result` 放在 user turn），或者把 P2 诚实地改名为"网关兼容性验证"，另设 P2b 用结构不同的协议。

### 5.7 "core ≤ 600 行"是偏弱的腐化指标

LOC 容易被"压行"和"拆文件"游戏化（把 `context.py` 挪进 `memory/` 就达标了，逻辑还在核心里）。建议换成三条组合指标：

- core 的**文件数 ≤ 5**，且**没有任何 core 文件 import 实现层**（CI 已保证）；
- 探针一的**耗时与改动文件数**（这才是"可扩展性"的真实温度计）；
- core 的**外部依赖数**（只允许 pydantic + 标准库）。

LOC 保留为警报器即可。

---

## 6. 风险重排

原风险表 8 条基本准确，但**头号风险判断偏了**。"过度抽象"是症状，机制是下面三条：

| 新排序 | 风险 | 为什么排在前面 |
|---|---|---|
| 1 | **契约层被实现细节污染** | `ToolContext`、钩子、token 计数三处都会逼你把 runtime 的类型塞进 contracts。一旦发生，import-linter 只能靠"加例外"通过，架构从此靠自觉 |
| 2 | **W4 + W6 时间挤压** | 这两周是分水岭和基线，且都在预算最紧的位置（5.3）。一旦挤压，通常的应对是"评测先放放"，而那正是最难偿还的债 |
| 3 | **安全承诺过度** | "带沙箱的 run_command"给了错误的安全感（4.3）。真实事故成本远高于抽象过度 |
| 4 | 过度抽象 | 保留原判断，但降为第 4——三次法则 + W1 的三契约已经把它的概率压下来了 |
| 5 | 范围蔓延 / 模型不稳定 / 上下文失控 / 成本 | 与原表一致 |

---

## 7. 目录修订建议

```diff
  src/mathieu_agent/
    contracts/
      message.py  model.py  tool.py  policy.py  trace.py  channel.py
+     events.py          # AgentEvent（W2 加，见 3.5）
+     hooks.py           # Hook 契约（W5 加，见 3.3）
+     env.py             # Workspace / Approver / Canceller / EventSink / Clock（W1 加，见 3.2）
-     memory.py          # v0.1 只留 Compactor；Store 挪到 v0.2
    core/
      loop.py state.py context.py errors.py
    registry/
-     plugins.py         # entry points 发现 → v0.2
+     __init__.py        # 被动容器：register / get / list（见 3.1）
    providers/
      openai_compat.py fake.py
    tools/
      _template.py
      builtin/fs.py shell.py web.py search.py
    runtime/
      executor.py sandbox.py approval.py
+     artifacts.py       # 写 artifact + 回填路径（W2，见 4.2）
    memory/
      window.py summarize.py
-     store_sqlite.py    # → v0.2（见 4.5）
    obs/
      trace_jsonl.py
-     metrics.py         # 并入 evals 报告（见 5.4）
    evals/runner.py
    interfaces/cli.py
    app.py
+   app_discovery.py     # 内置插件装配清单（见 3.1）
  prompts/               # 新增：版本化系统提示（见 4.6）
    base.md  profiles/coding.md  ...
```

---

## 8. W4 动工前必须定下的 6 个决定

| # | 决定 | 影响面 | 建议答案 |
|---|---|---|---|
| 1 | registry 是"被动容器"还是"自注册" | W5 一天工时、import 规则 | 被动容器；发现逻辑进 `app` |
| 2 | contracts 是否引入 5 个窄 Protocol | 全部工具的可测性、contracts 纯净度 | 引入；`ToolContext` 只依赖 Protocol |
| 3 | 是否在 W2 定义 `AgentEvent` 事件流 | P3 探针成本、CLI/SSE/eval 三处复用 | 定义；CLI 只是 renderer |
| 4 | token 策略：事前估算 + 事后 usage | 上下文配额、金额预算、压缩阈值 | 两者分离；价格表进配置 |
| 5 | artifact 目录约定 | 沙箱规则、list_dir 行为、git 污染 | `<workspace>/.mathieu/artifacts/<run_id>/`，只读、隐藏 |
| 6 | `run_command` 的定位 | 安全承诺口径、W2 验收 | v0.1 只做"永远审批 + 明示非沙箱"；真沙箱 v0.2 |

这 6 条每一条都有"不做会怎样"的具体后果，且都落在 W5 之前——**现在定，成本是 2 小时讨论；W5 再定，成本是返工**。

---

## 9. 可以忽略的问题

为了不让评审变成挑刺，明确说明我认为**不值得改**的地方：

- `max_steps = 20`、截断 4000 字符、压缩阈值 40%、保留 6 轮——这些初始值是合理的，按 trace 调即可，不必现在论证。
- 用 JSONL 而不是 OpenTelemetry——v0.1 正确。
- 评测不进 CI——正确，且理由充分。
- 单人 9 周做这件事——可行，前提是 5.4 的再平衡。

---

**最后一句**：这份计划真正的资产不是那 6 个扩展点，而是 **`tests/contract/` + `fake` provider + 4 个探针**。扩展点可以改、目录可以挪，这三样一旦建成，架构就有自我纠错的能力。所以如果时间不够，砍功能，别砍测试。
