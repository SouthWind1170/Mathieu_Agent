"""冒烟测试：包可导入，CLI 骨架可用。"""

from __future__ import annotations

import mathieu_agent
from mathieu_agent.interfaces.cli import build_parser, main


def test_version_is_set() -> None:
    assert mathieu_agent.__version__


def test_cli_without_task_prints_help_and_exits_zero() -> None:
    assert main([]) == 0


def test_cli_parser_accepts_task_and_profile() -> None:
    args = build_parser().parse_args(["读一下 README", "--profile", "coding"])
    assert args.task == ["读一下 README"]
    assert args.profile == "coding"
