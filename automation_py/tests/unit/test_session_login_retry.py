"""_ui_login 重试口径：单次尝试内 Playwright 超时视为瞬态，关会话后整个重来 1 次。

背景（2026-12-24 线上）：平台选择页 ``.body-con .item`` 偶发不渲染（卡片完全依赖
``select.do``，生产上该接口异常时断连/空白而不是报可读错误），第 17 个账号卡满
40s 后整链失败。密码错/验证码连错、平台页没有目标平台等非超时错误不在此重试。
"""
from __future__ import annotations

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from core.session import BrowserSession

PLATFORM_TIMEOUT = (
    'Page.wait_for_selector: Timeout 40000ms exceeded.\n'
    'Call log:\n'
    '  - waiting for locator(".body-con .item") to be visible\n'
)


def _session() -> BrowserSession:
    return BrowserSession(None, None, "cy-byd", "采购交易系统", role_keyword="供应商")


def test_timeout_once_then_success_retries_and_closes_context(monkeypatch, capsys):
    s = _session()
    calls = {"attempts": 0, "closed": 0}

    def fake_once(self, max_attempts):
        calls["attempts"] += 1
        if calls["attempts"] == 1:
            raise PlaywrightTimeoutError(PLATFORM_TIMEOUT)
        self.role = "供应商"

    def fake_close(self):
        calls["closed"] += 1

    monkeypatch.setattr(BrowserSession, "_ui_login_once", fake_once)
    monkeypatch.setattr(BrowserSession, "close", fake_close)
    s._ui_login()

    assert calls == {"attempts": 2, "closed": 1}
    assert s.role == "供应商"
    out = capsys.readouterr().out
    assert "cy-byd" in out and "重试 1/1" in out
    assert ".body-con .item" in out  # 日志要带上超时的定位器，方便事后定位


def test_timeout_twice_raises_second_error(monkeypatch):
    s = _session()
    calls = {"attempts": 0}

    def fake_once(self, max_attempts):
        calls["attempts"] += 1
        raise PlaywrightTimeoutError(f"Timeout 40000ms exceeded (attempt {calls['attempts']})")

    monkeypatch.setattr(BrowserSession, "_ui_login_once", fake_once)
    monkeypatch.setattr(BrowserSession, "close", lambda self: None)
    with pytest.raises(PlaywrightTimeoutError, match="attempt 2"):
        s._ui_login()
    assert calls["attempts"] == 2  # 首次 1 次 + 重试 1 次，不再多试


def test_non_timeout_error_is_not_retried(monkeypatch):
    """平台页没有目标平台属于账号配置问题，重登也不会变好，直接抛。"""
    s = _session()
    calls = {"attempts": 0}

    def fake_once(self, max_attempts):
        calls["attempts"] += 1
        raise RuntimeError('平台选择页没有 采购交易系统；可选：[]')

    monkeypatch.setattr(BrowserSession, "_ui_login_once", fake_once)
    monkeypatch.setattr(BrowserSession, "close", lambda self: None)
    with pytest.raises(RuntimeError, match="平台选择页没有"):
        s._ui_login()
    assert calls["attempts"] == 1


def test_success_first_time_does_not_retry_or_close(monkeypatch):
    s = _session()
    calls = {"attempts": 0, "closed": 0}

    def fake_once(self, max_attempts):
        calls["attempts"] += 1
        self.role = "供应商"

    monkeypatch.setattr(BrowserSession, "_ui_login_once", fake_once)
    monkeypatch.setattr(BrowserSession, "close", lambda self: calls.__setitem__("closed", calls["closed"] + 1))
    s._ui_login()

    assert calls == {"attempts": 1, "closed": 0}
    assert s.role == "供应商"
