"""S01 同名申请防重（纯 UI）：不依赖环境/页面，用桩验证拦截逻辑。"""
from __future__ import annotations

import pytest

from flows import s01_apply as s01


class _Stop(Exception):
    """哨兵：证明代码已越过防重检查继续往下走。"""


def _ctx() -> dict:
    return {"project_name": "同名测试项目"}


class _FakePage:
    def __init__(self, exists: bool):
        self.exists = exists
        self.launch_calls = 0

    def search_applications(self, name="", code=""):
        return None

    def has_application(self, name):
        return self.exists

    def open_launch_tab(self):
        self.launch_calls += 1
        raise _Stop()


def test_duplicate_name_blocks_before_page(monkeypatch):
    page = _FakePage(exists=True)
    monkeypatch.setattr(s01, "ProcurementApplyPage", lambda session: page)
    with pytest.raises(AssertionError) as exc:
        s01.s01_apply(object(), _ctx())
    message = str(exc.value)
    assert "同名采购申请已存在" in message
    assert page.launch_calls == 0, "命中同名后不应再切回发起页签"


def test_unique_name_continues(monkeypatch):
    page = _FakePage(exists=False)
    monkeypatch.setattr(s01, "ProcurementApplyPage", lambda session: page)
    with pytest.raises(_Stop):
        s01.s01_apply(object(), _ctx())
    assert page.launch_calls == 1
