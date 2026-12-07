"""配置契约测试：default.toml 与 profile 的必备键必须存在。

配置是 v0.1 唯一的"行为开关"，它一旦漂移，所有评测结论都不可比。
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest

CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"


def _load(path: Path) -> dict[str, Any]:
    with path.open("rb") as fh:
        return tomllib.load(fh)


def test_default_config_has_required_sections() -> None:
    cfg = _load(CONFIG_DIR / "default.toml")

    assert cfg["agent"]["max_steps"] > 0
    assert cfg["agent"]["max_tokens"] > 0
    assert cfg["model"]["provider"]
    assert cfg["model"]["model"]
    assert isinstance(cfg["tools"]["enabled"], list) and cfg["tools"]["enabled"]
    assert cfg["sandbox"]["allow_outside"] is False


def test_api_key_is_env_placeholder_not_literal() -> None:
    cfg = _load(CONFIG_DIR / "default.toml")
    # 密钥只能以 ${ENV} 形式出现，绝不允许落盘明文
    assert cfg["model"]["api_key"].startswith("${")


@pytest.mark.parametrize("profile", ["coding", "research"])
def test_profile_is_partial_override(profile: str) -> None:
    cfg = _load(CONFIG_DIR / "profiles" / f"{profile}.toml")
    # profile 只写差异项，因此必须声明自己的 name 与非空工具集
    assert cfg["agent"]["name"] == profile
    assert cfg["tools"]["enabled"]
