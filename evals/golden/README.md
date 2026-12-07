# golden tasks（评测任务）

**这个目录是项目最值钱的数据，不是代码。**

## 设计原则

| 原则 | 含义 |
|---|---|
| **客观判据** | 文件内容对不对、命令是否成功、关键事实是否齐全——而不是"看起来还行" |
| **≥ 20% 负例** | 必须包含"应该失败 / 应该拒绝"的任务，否则测不出越权 |
| **覆盖度优先于数量** | 典型 / 边界 / 恶意 各占约 1/3 |
| **判据宁粗勿飘** | 粗糙但稳定的判据 > 精细但每次结果不同的判据 |

## 文件格式（W6 定稿）

```json
{
  "id": "read-and-summarize",
  "category": "typical",
  "task": "读一下 README.md，告诉我这个项目是做什么的",
  "setup": { "fixtures": ["README.md"] },
  "checks": [
    { "kind": "contains_all", "value": ["Agent", "可插拔"] },
    { "kind": "exit_code", "value": 0 }
  ],
  "budget": { "max_steps": 8 }
}
```

## 状态

W0：目录占位 + 本文档。W6 起填 20~30 条，并接上 `src/mathieu_agent/evals/runner.py`。

> 评测不进 CI：跑真实模型，有成本、有波动。CI 保证"代码没坏"，评测保证"效果没退"。
