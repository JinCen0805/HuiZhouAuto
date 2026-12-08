"""S01 同名申请防重（纯 UI）：不依赖环境/页面，用桩验证拦截逻辑。"""
from __future__ import annotations

import pytest

from flows import s01_apply as s01
from pages.procurement_apply import ProcurementApplyPage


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


def test_rejected_reserve_uuid_from_backend_message():
    message = "储备项目不可引用或已被占用：6DA493AA9CE54148A93CF21F0D207075"
    assert s01._rejected_reserve_uuid(message) == "6da493aa9ce54148a93cf21f0d207075"
    assert s01._rejected_reserve_uuid("保存失败，请稍后重试") == ""
    assert s01._rejected_reserve_uuid("") == ""


class _FakePlans(ProcurementApplyPage):
    """只替换“读可组合分组”这一步，验证排除逻辑。"""

    def __init__(self, groups):
        self._groups = groups

    def selectable_plan_groups(self):
        return [list(group) for group in self._groups]


def _plan(uuid: str, eligible: bool = True) -> dict:
    return {"uuid": uuid, "type": "服务类", "gov": "否", "sme": "否",
            "text": f"计划-{uuid}", "eligible": eligible}


def test_compatible_group_skips_blocked_plan():
    blocked_uuid = "6da493aa9ce54148a93cf21f0d207075"
    page = _FakePlans([[_plan("a" * 32), _plan(blocked_uuid), _plan("b" * 32)],
                       [_plan("c" * 32), _plan("d" * 32), _plan("e" * 32)]])
    picked = page.compatible_plan_group(3, exclude={blocked_uuid})
    assert [p["uuid"] for p in picked] == ["c" * 32, "d" * 32, "e" * 32]


def test_compatible_group_raises_when_all_groups_blocked():
    blocked_uuid = "6da493aa9ce54148a93cf21f0d207075"
    page = _FakePlans([[_plan("a" * 32), _plan(blocked_uuid), _plan("b" * 32)]])
    with pytest.raises(LookupError):
        page.compatible_plan_group(3, exclude={blocked_uuid})


def test_compatible_group_prefers_eligible_plans():
    """未生效/审批未通过的计划优先避开（页面允许勾选、后端会拒）。"""
    page = _FakePlans([[_plan("a" * 32), _plan("b" * 32), _plan("f" * 32, eligible=False)],
                       [_plan("c" * 32), _plan("d" * 32), _plan("e" * 32)]])
    picked = page.compatible_plan_group(3)
    assert [p["uuid"] for p in picked] == ["c" * 32, "d" * 32, "e" * 32]


def test_compatible_group_falls_back_when_nothing_eligible():
    page = _FakePlans([[_plan("a" * 32), _plan("b" * 32), _plan("f" * 32, eligible=False)]])
    picked = page.compatible_plan_group(3)
    assert len(picked) == 3  # 没有干净组时仍返回，交给保存失败后的排除重试


class _FakeSingleLaunchPage:
    """单条发起路径的桩：记录点开的计划下标，按顺序返回保存结果。"""

    def __init__(self, entries, save_results):
        self.entries = entries
        self.save_results = list(save_results)
        self.clicked: list[int] = []
        self.last_error_text = "储备项目不可引用或已被占用：" + "d" * 32

    def search_applications(self, name="", code=""):
        return None

    def has_application(self, name):
        return False

    def open_launch_tab(self):
        return None

    def selectable_plan_count(self):
        return len(self.entries)

    def selectable_plan_entries(self):
        return list(self.entries)

    def click_single_launch(self, index=0):
        self.clicked.append(index)
        return object()

    def fill_draft(self, frame, data):
        return None

    def save_draft(self):
        return self.save_results.pop(0) if self.save_results else True

    def open_applications_tab(self):
        raise _Stop()


def test_single_launch_prefers_eligible_plan(monkeypatch):
    """单条发起也先挑后端会放行的计划，不再“打开弹窗→被拒→换下一个”。"""
    page = _FakeSingleLaunchPage([
        {"index": 0, "text": "未生效计划", "uuid": "a" * 32, "eligible": False},
        {"index": 1, "text": "已生效计划", "uuid": "b" * 32, "eligible": True},
    ], [True])
    monkeypatch.setattr(s01, "ProcurementApplyPage", lambda session: page)
    with pytest.raises(_Stop):
        s01.s01_apply(object(), _ctx())
    assert page.clicked == [1]


def test_single_launch_skips_rejected_plan(monkeypatch):
    page = _FakeSingleLaunchPage([
        {"index": 0, "text": "计划X", "uuid": "b" * 32, "eligible": True},
        {"index": 1, "text": "计划Y", "uuid": "c" * 32, "eligible": True},
    ], [False, True])
    monkeypatch.setattr(s01, "ProcurementApplyPage", lambda session: page)
    with pytest.raises(_Stop):
        s01.s01_apply(object(), _ctx())
    assert page.clicked == [0, 1]
