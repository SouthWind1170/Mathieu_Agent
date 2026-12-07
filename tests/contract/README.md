# 契约测试（contract tests）

**规则：任何插件都必须通过同一组测试，不允许为自己开后门。**

这是"可扩展性"从口号变成事实的地方。核心循环不 import 具体实现，唯一的保证就是：
新实现只要通过这套测试，就可以被 `app` 换进去。

## 组织方式

```
tests/contract/
├─ test_tool_contract.py       # 每个工具的实现都必须通过
├─ test_provider_contract.py   # 每个模型 adapter 都必须通过
├─ test_compactor_contract.py  # 每个压缩策略都必须通过（W4）
└─ conftest.py                 # 提供参数化的实现清单
```

命名约定：`test_<契约>_<实现>.py`，用 `pytest.mark.parametrize` 遍历实现清单，
让"新增一个实现"自动进入测试，而不是靠人记得加。

## 与单元测试的分工

| | 单元测试 | 契约测试 |
|---|---|---|
| 对象 | 纯函数、内部细节 | 插件的对外行为 |
| 数量 | 40+ | 每个扩展点一套 |
| 作用 | 防回归 | 插件质量的一致性门槛 |

## 状态

W0：目录占位。W1 起随 `ModelProvider` 落地第一批；W2 补 `Tool`；W4 补 `Compactor`。
