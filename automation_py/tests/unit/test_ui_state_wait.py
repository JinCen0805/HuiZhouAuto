"""状态等待口径：新流程「待分包」也算采购发起完成；超时报错要带上实际状态。"""
from __future__ import annotations

import pytest

from flows import ui_state


class _FakeApplyPage:
    """只提供 wait_request_status 用到的两个方法。"""

    def __init__(self, status: str):
        self.status = status
        self.searched: list[str] = []

    def search_applications(self, name="", code=""):
        self.searched.append(name)

    def application_status(self, name):
        return self.status


def _patch_page(monkeypatch, status: str) -> _FakeApplyPage:
    page = _FakeApplyPage(status)
    monkeypatch.setattr(ui_state, "apply_page", lambda session: page)
    return page


def test_wait_request_status_accepts_pending_subpackage(monkeypatch):
    _patch_page(monkeypatch, ui_state.REQ_WAIT_PACKAGE)
    status = ui_state.wait_request_status(
        object(), "项目A", (ui_state.REQ_WAIT_PACKAGE, ui_state.REQ_WAIT_SUPERVISOR), timeout_s=5)
    assert status == ui_state.REQ_WAIT_PACKAGE


def test_wait_request_status_accepts_legacy_supervisor_state(monkeypatch):
    """旧栈（本地参考栈）确认后仍进「待分配监督员」，不能因此判失败。"""
    _patch_page(monkeypatch, ui_state.REQ_WAIT_SUPERVISOR)
    status = ui_state.wait_request_status(
        object(), "项目A", (ui_state.REQ_WAIT_PACKAGE, ui_state.REQ_WAIT_SUPERVISOR), timeout_s=5)
    assert status == ui_state.REQ_WAIT_SUPERVISOR


def test_wait_request_status_timeout_reports_actual_status(monkeypatch):
    """超时消息必须带实际状态，避免只看到「最后结果：None」无从定位。"""
    _patch_page(monkeypatch, ui_state.REQ_DRAFT)
    with pytest.raises(TimeoutError) as exc:
        ui_state.wait_request_status(object(), "项目A", (ui_state.REQ_WAIT_PACKAGE,), timeout_s=0)
    message = str(exc.value)
    assert ui_state.REQ_DRAFT in message
    assert "实际" in message
