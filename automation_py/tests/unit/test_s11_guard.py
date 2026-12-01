"""S11 守卫：列表既无「规划抽取」入口、也不是"已规划"时，给出可操作的报错。

背景：论证开始时间一过，调研论证列表不再渲染「规划抽取/勾选专家/拨号登记」，
S11 会先抛 "未找到按钮"，看不出要延期；守卫把提示改成明确的处理办法。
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

    def extract_status_of(self, name):
        return "人数不足"

    def has_action(self, name, text):
        return False

    def progress_of(self, name):
        return 0, 3


def _install(monkeypatch, monkeypatch_target, attr, value):
    monkeypatch.setattr(monkeypatch_target, attr, value)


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
    assert "延期" in message
