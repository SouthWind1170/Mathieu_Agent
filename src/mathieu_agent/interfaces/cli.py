"""CLI 入口。

W0 只提供可安装、可测试的命令骨架；W2 起 ``ma run "任务"`` 会真正启动 ``AgentLoop``
并逐步打印 trace。
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from mathieu_agent import __version__

__all__ = ["build_parser", "main"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ma",
        description="Mathieu Agent —— 可扩展的通用 Agent 框架",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("task", nargs="*", help='要做的事，例如：ma "读一下 README 并总结"')
    parser.add_argument("--config", default="configs/default.toml", help="配置文件路径")
    parser.add_argument("--profile", default=None, help="场景名，对应 configs/profiles/<name>.toml")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    task = " ".join(args.task).strip()
    if not task:
        parser.print_help()
        return 0

    # TODO(W2): 读配置 → app.build() → AgentLoop.run(task) → 逐步渲染事件
    print(f"[W0] 骨架就绪。任务：{task}")
    print(f"     配置：{args.config}（profile={args.profile}）")
    print("     W2 起这里会启动 AgentLoop 并逐步打印每一步。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
