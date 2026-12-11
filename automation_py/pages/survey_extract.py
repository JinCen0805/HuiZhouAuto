"""调研论证规划页（S11，线下论证规划）。

2026-12-09 市场调研一期改造后，线下论证**不再抽取专家**：
- 规划页 ``surveyArgument/extract.html`` 只落「论证方式（线下）/论证开始/结束时间/论证地点」；
- 抽取人数、抽取方式、通知方式、科室条件等全部被前端隐藏（线下不提交这些字段），
  保存后也不弹勾选页、不触发专家库建项；
- 保存成功提示「线下论证规划已保存，请录入线下人员名单」，随后在「完善线下论证」
  （``offline.html``）里手填名单并上传论证报告。

旧版「规划抽取 → 勾选专家 → 拨号登记 → 已抽名单」只适用于线上论证，已从本模块移除。
选择器依据 openresty a8f13bac（12-11 同步点）。
"""
from __future__ import annotations

import time

from core import browser as browser_helpers
from pages.common import READY_TIMEOUT_MS, click_row_event

EXTRACT_URL_PATTERN = "surveyArgument/extract.html"
TIME_FMT = "%Y-%m-%d %H:%M:%S"


def _frame_exists(page, pattern: str) -> bool:
    return any(pattern in f.url for f in page.frames)


class SurveyExtractPage:
    def __init__(self, list_page, session):
        """list_page：已打开并搜索好的 SurveyArgumentPage。"""
        self.list_page = list_page
        self.session = session
        self.page = session.page
        self.frame = list_page.frame

    # ── 通用 ─────────────────────────────────────────────────
    def _select_radio(self, frame, name: str, value: str, required: bool = True) -> bool:
        """Layui 会重绘单选：点 input 后面的渲染节点，再校验原生 input 已选中。"""
        selector = f"input[name='{name}'][value='{value}']"
        target = frame.locator(selector)
        if target.count() == 0:
            if required:
                raise LookupError(f"规划页缺少单选项 {name}={value}")
            return False
        rendered = frame.locator(f"{selector} + .layui-form-radio")
        try:
            rendered.first.wait_for(state="visible", timeout=10000)
            rendered.first.click()
        except Exception:  # noqa: BLE001 - 未重绘时直接勾原生 input
            target.first.check(force=True)
        try:
            frame.wait_for_function(
                "(s) => { const el = document.querySelector(s); return !!el && el.checked; }",
                arg=selector, timeout=5000,
            )
        except Exception as exc:  # noqa: BLE001 - 带上选择器，便于定位
            raise AssertionError(f"规划页单选项未选中：{name}={value}") from exc
        return True

    @staticmethod
    def _set_readonly_date(frame, selector: str, value: str) -> None:
        """laydate 的 readonly 输入框不能 fill；页面提交时只读 .val()，直接设值即可。"""
        frame.evaluate(
            "([s, v]) => { const el = document.querySelector(s); if (!el) throw new Error('缺少 ' + s); el.value = v; }",
            [selector, value],
        )

    def _wait_frame(self, pattern: str, timeout_ms: int = READY_TIMEOUT_MS):
        return browser_helpers.get_frame(self.page, pattern, timeout_ms=timeout_ms)

    # ── 线下论证规划 ──────────────────────────────────────────
    def open_extract(self, project_name: str):
        """新行按钮是「规划抽取」，已规划未开始时是「修改线下规划」，事件同为 extract。"""
        click_row_event(self.page, self.frame, project_name, "extract")
        frame = self._wait_frame(EXTRACT_URL_PATTERN)
        frame.locator("#saveExtract").wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        return frame

    def fill_offline_plan(self, frame, *, gather_place: str, gather_minutes: int = 5,
                          gather_hours: float = 2) -> tuple[str, str]:
        """填线下论证规划：方式=线下 / 论证起止时间 / 地点（不再填抽取相关字段）。"""
        self._select_radio(frame, "argumentMode", "OFFLINE", required=False)
        start = time.strftime(TIME_FMT, time.localtime(time.time() + gather_minutes * 60))
        end = time.strftime(TIME_FMT, time.localtime(time.time() + gather_minutes * 60
                                                     + int(gather_hours * 3600)))
        self._set_readonly_date(frame, "#gatherTime", start)
        self._set_readonly_date(frame, "#gatherEndTime", end)
        frame.fill("#gatherPlace", gather_place)
        return start, end

    def _read_msg(self, frame) -> str:
        """读取浮层提示；弹窗 iframe 在请求成功后会被页面自己关闭，读不到就返回空串。"""
        try:
            return browser_helpers.wait_for_msg(self.page, frame, timeout_ms=500)
        except Exception:  # noqa: BLE001 - Frame was detached 等同于弹窗已关闭
            return ""

    def save_offline_plan(self, frame, timeout_ms: int = 30000) -> str:
        """点「保存规划」（线下态按钮文案）：成功会关窗并提示录入线下人员名单。"""
        last_msg = ""
        frame.locator("#saveExtract").click()
        deadline = time.time() + timeout_ms / 1000
        while time.time() < deadline:
            if not _frame_exists(self.page, EXTRACT_URL_PATTERN):
                last_msg = last_msg or self._read_msg(frame)
                if last_msg:
                    print(f"[S11] 规划保存提示：{last_msg}")
                return last_msg
            last_msg = self._read_msg(frame) or last_msg
            self.page.wait_for_timeout(300)
        raise AssertionError(f"保存线下论证规划后弹窗未关闭：{last_msg or '无提示信息'}")
