"""S11 守卫：列表既无「规划抽取」入口、也不是"已规划"时，给出可操作的报错。

背景：2026-12-09 起线下论证不抽取专家，规划页只落论证起止与地点；列表按钮按
「规划抽取（新行）→ 修改线下规划 + 完善线下论证（已规划）→ 查看线下论证信息（已提交）」变化。
论证开始时间一过或规划已存在时不再有「规划抽取」，S11 会先抛"未找到按钮"，
守卫把提示改成明确的处理办法（不再提已废弃的「延期」）。
"""
from __future__ import annotations

import sys
import types

import pytest

from flows.s11_extract import s11_extract


class _FakeList:
    def __init__(self, session):
        self.session = session
        self.frame = None

    def search(self, name):
        return None

    def state_of(self, name):
        return "待完善论证信息"

    def extract_status_of(self, name):
        return "线下论证"

    def has_action(self, name, text):
        return False

    def progress_of(self, name):
        return 0, 0


def test_missing_extract_entry_raises_actionable_error(monkeypatch):
    import pages.survey_argument as survey_argument
    import pages.survey_extract as survey_extract

    monkeypatch.setattr(survey_argument, "SurveyArgumentPage", _FakeList)
    monkeypatch.setitem(sys.modules, "pages.survey_extract", survey_extract)
    monkeypatch.setattr(survey_extract, "SurveyExtractPage", lambda *a, **k: types.SimpleNamespace())

    session = types.SimpleNamespace(cfg=types.SimpleNamespace(is_local=False))
    with pytest.raises(AssertionError) as exc:
        s11_extract(session, {"project_name": "UI自动化-测试项目"})
    message = str(exc.value)
    assert "规划抽取" in message
    assert "修改线下规划" in message
    assert "完善线下论证" in message
