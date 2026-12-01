"""Chromium 路径解析：显式指定优先，未指定则回落 Playwright 自带浏览器。"""
from __future__ import annotations

import pytest

from core.browser import chromium_path
from core.config import Config


def _cfg(path: str, from_env: bool = False) -> Config:
    return Config(chromium_path=path, chromium_from_env=from_env)


def test_uses_existing_explicit_path(tmp_path):
    exe = tmp_path / "chrome.exe"
    exe.write_bytes(b"x")
    assert chromium_path(_cfg(str(exe))) == str(exe)


def test_missing_default_path_falls_back_to_playwright(tmp_path):
    """默认路径在别的机器上不存在时返回空串 → launch() 不传 executable_path。"""
    assert chromium_path(_cfg(str(tmp_path / "not-exist" / "chrome.exe"))) == ""


def test_missing_env_path_raises(tmp_path):
    """HP_CHROMIUM 显式指定错了要报错，不能静默回落。"""
    with pytest.raises(FileNotFoundError):
        chromium_path(_cfg(str(tmp_path / "not-exist" / "chrome.exe"), from_env=True))


def test_empty_path_falls_back():
    assert chromium_path(_cfg("")) == ""
