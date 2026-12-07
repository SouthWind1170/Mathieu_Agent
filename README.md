# Mathieu Agent

> 可扩展的通用 Agent 框架：核心循环极简（目标 ≤ 600 行），模型、工具、通道、记忆、策略全部可插拔。
> v0.1 起步形态：CLI + DeepSeek + 5 个内置工具，能"读文件、查目录、执行命令、抓网页、搜索"。

- 版本：`0.1.0.dev0` ｜ Python 3.12 ｜ asyncio ｜ Pydantic（schema 单一来源）｜ TOML 配置 ｜ pytest

## 当前状态

**W0 已完成**：目录骨架、CI（4 个 job）、配置、两篇 ADR。
`src/` 下的模块目前是带 `TODO(Wx)` 的空壳，按周填实——这是刻意的：先让 CI 全绿，再让代码长出来。

| 里程碑 | 状态 | 产出 |
|---|---|---|
| W0 准备 | ✅ 完成 | 骨架 / CI / 配置 / ADR 0001-0002 |
| W1 契约 | ⬜ 待开工 | Message 模型 + `openai_compat` + `fake` + 契约测试 |
| W2 纵向切片 | ⬜ | 单轮工具调用 + 3 个工具 + CLI + trace |
| W3 循环预算 | ⬜ | 多轮 + 五重停止条件 + 错误回灌 |
| W4 上下文 | ⬜ | 截断 + artifact + 摘要压缩 |
| W5 插件化 | ⬜ | registry / 配置 / 策略 / 审批 / 钩子（**探针一**） |
| W6 观测评测 | ⬜ | trace 回放 + 20~30 条 golden + 评测报告 |
| W7 扩展验证 | ⬜ | 第二通道或子 Agent（**探针二、三**） |
| W8 硬化发布 | ⬜ | 失败模式测试 + 文档 + v0.1 |

## 快速开始

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
pre-commit install

ma "读一下 README 并总结"   # W2 起真正可用；当前只回显参数
pytest                      # 单元 + 契约 + e2e（全部用 fake，不出网）
lint-imports                # 依赖方向检查（架构约束）
```

密钥只走环境变量，绝不入库：

```bash
cp .env.example .env        # 然后填 DEEPSEEK_API_KEY
```

## 目录结构

```
Mathieu_Agent/
├─ pyproject.toml            # 依赖 / ruff / pyright / pytest / 三条 import-linter 契约
├─ configs/
│  ├─ default.toml           # 默认配置
│  └─ profiles/              # 场景覆盖：coding.toml / research.toml
├─ docs/
│  ├─ 如何新增一个工具.md
│  ├─ 如何接入一个模型.md
│  └─ adr/                   # 0001-非目标 / 0002-依赖方向
├─ src/mathieu_agent/
│  ├─ contracts/             # ★ 纯接口与数据模型，零内部依赖
│  ├─ core/                  # ★ 唯一的 while 循环：loop / state / context / errors
│  ├─ registry/              # 注册与发现
│  ├─ providers/             # openai_compat.py + fake.py
│  ├─ tools/
│  │  ├─ _template.py        # 新工具模板
│  │  └─ builtin/            # fs / shell / web / search
│  ├─ runtime/               # executor / sandbox / approval
│  ├─ memory/                # window / summarize / store_sqlite
│  ├─ obs/                   # trace_jsonl / metrics
│  ├─ evals/                 # runner
│  ├─ interfaces/            # cli
│  └─ app.py                 # 装配入口（唯一允许看见全部实现的模块）
├─ tests/
│  ├─ unit/                  # 纯函数，毫秒级
│  ├─ contract/              # ★ 任何插件都必须通过的兼容性测试
│  └─ e2e/                   # 用 fake 跑完整循环
└─ evals/golden/             # 评测任务（数据，不随包发布）
```

## 依赖规则（CI 强制，不可商量）

真实形状是 **DAG + 依赖倒置**，不是栈：

1. `contracts` 零内部依赖——只有数据结构与 Protocol。
2. `core` 与所有实现层（providers / tools / runtime / memory / obs / registry）**只向下依赖 `contracts`**。
3. 跨层装配边**只允许从 `app` 出发**，`app` 是唯一的装配根。

这三句话被编码成 `pyproject.toml` 里的三条 import-linter 契约，`make` 不了例外。
理由与代价见 [ADR 0002](docs/adr/0002-依赖方向.md)。

## 六个扩展点

| # | 扩展点 | 契约 | 加东西时要改 |
|---|---|---|---|
| 1 | 工具 | `Tool`：spec + execute | 新建 1 个文件 + 配置登记 |
| 2 | 模型 | `ModelProvider`：chat | 新建 1 个 adapter |
| 3 | 通道 | `Channel`：接收输入、输出事件 | 新建 1 个 adapter |
| 4 | 记忆 | `Compactor` / `Store` | 新建 1 个实现 |
| 5 | 策略 | `Policy`：风险 → 允许/询问/拒绝 | 写一个策略规则 |
| 6 | 钩子 | 中间件：before/after model、tool | 写一个函数 |

**任何新能力，先问它属于哪个扩展点；答不上来，说明它不该加。**

## 文档

- [开发计划](Mathieu_Agent_开发计划.md)
- [Agent 从零开发指南](Agent从零开发指南.md)
- [架构评审](Mathieu_Agent_架构评审.md)
- [ADR 0001 非目标](docs/adr/0001-非目标.md) ｜ [ADR 0002 依赖方向](docs/adr/0002-依赖方向.md)
