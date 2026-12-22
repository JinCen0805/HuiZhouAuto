"""审批弹窗：等弹层入场动画结束 + 勾「通过」未生效时重试（2026-12-22 线上点击竞态）。"""
from __future__ import annotations

import pytest

from pages.approval_workbench import ApprovalWorkbenchPage

settle = ApprovalWorkbenchPage.wait_open_animation_done
choose = ApprovalWorkbenchPage._choose_pass


class _FakePage:
    def __init__(self):
        self.waits = 0

    def wait_for_timeout(self, ms: int) -> None:
        self.waits += 1


class _FakeElement:
    """bounding_box 依次返回 boxes；用完后一直返回最后一个。"""

    def __init__(self, boxes):
        self._boxes = list(boxes)
        self.calls = 0

    def bounding_box(self):
        self.calls += 1
        if len(self._boxes) > 1:
            return self._boxes.pop(0)
        return self._boxes[0]


class _FakeFrame:
    def __init__(self, boxes, element_error: bool = False):
        self.page = _FakePage()
        self.element = _FakeElement(boxes)
        self.element_error = element_error

    def frame_element(self):
        if self.element_error:
            raise RuntimeError("Frame has been detached")
        return self.element


def test_settle_waits_until_box_stops_changing():
    """动画中：scale 0.5 → 0.8 → 1.0，第 3、4 次一致才算结束。"""
    frame = _FakeFrame([
        {"x": 400.0, "y": 225.0, "width": 800.0, "height": 450.0},
        {"x": 240.0, "y": 135.0, "width": 1120.0, "height": 630.0},
        {"x": 200.0, "y": 100.0, "width": 1200.0, "height": 700.0},
    ])
    assert settle(frame, timeout_ms=3000, interval_ms=0) is True
    assert frame.element.calls == 4
    assert frame.page.waits == 3


def test_settle_tolerates_sub_pixel_jitter():
    frame = _FakeFrame([
        {"x": 200.3, "y": 100.2, "width": 1200.4, "height": 700.1},
        {"x": 200.4, "y": 100.1, "width": 1200.3, "height": 700.2},
    ])
    assert settle(frame, timeout_ms=3000, interval_ms=0) is True


def test_settle_returns_false_without_raising_when_never_stable():
    """一直拿不到稳定盒子：超时返回 False，不抛错，交给后续步骤按原逻辑处理。"""

    class _Changing(_FakeElement):
        def bounding_box(self):
            self.calls += 1
            return {"x": 0.0, "y": 0.0, "width": 800.0 + self.calls, "height": 450.0}

    frame = _FakeFrame([])
    frame.element = _Changing([])
    assert settle(frame, timeout_ms=200, interval_ms=0) is False


def test_settle_returns_false_when_frame_element_unavailable():
    assert settle(_FakeFrame([], element_error=True), timeout_ms=200, interval_ms=0) is False


class _FakeChoice:
    def __init__(self, dialog):
        self.dialog = dialog

    def wait_for(self, **kwargs):
        return None

    def click(self):
        self.dialog.clicks += 1


class _FakeLocator:
    def __init__(self, dialog):
        self.dialog = dialog

    @property
    def first(self):
        return _FakeChoice(self.dialog)


class _FakeDialog:
    """前 miss_on 次点击不生效（模拟点偏到相邻 radio），之后才 checked。"""

    def __init__(self, miss_on: int = 0):
        self.clicks = 0
        self.miss_on = miss_on
        self.checked = False

    def locator(self, selector):
        assert "auditResult" in selector
        return _FakeLocator(self)

    def wait_for_function(self, expr, arg=None, timeout=None):
        if self.clicks <= self.miss_on:
            raise RuntimeError("Frame.wait_for_function: Timeout 1500ms exceeded.")
        self.checked = True


def test_choose_pass_single_click_when_hit():
    dialog = _FakeDialog(miss_on=0)
    choose(dialog)
    assert dialog.clicks == 1 and dialog.checked


def test_choose_pass_retries_after_miss():
    """第一次点偏（未选中）→ 重新定位再点 → 选中。"""
    dialog = _FakeDialog(miss_on=1)
    choose(dialog)
    assert dialog.clicks == 2 and dialog.checked


def test_choose_pass_fails_after_three_attempts():
    dialog = _FakeDialog(miss_on=5)
    with pytest.raises(AssertionError, match="3 次均未生效"):
        choose(dialog)
    assert dialog.clicks == 3 and not dialog.checked
