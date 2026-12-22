"""调研论证管理页（S11/S13 列表 + 线下论证信息页）。

2026-12-09 市场调研一期改造后，线下论证不再抽取专家、不再有独立「指定组长」动作：
- 列表行按钮：新行「规划抽取」（event=extract）→ 规划后变「修改线下规划」；
  有论证记录后出现「完善线下论证」（event=offlineInfo，承办干事未提交）/
  「查看线下论证信息」（已提交或非干事）；
- 线下论证信息在 ``surveyArgument/offline.html`` 弹窗内：手填人员名单（行内 radio 标记组长）、
  上传论证报告、提交并完成论证（提交后名单与报告一起锁定）；
- 旧 ``result.html``（上传论证结果）已删除，旧的 situation「设为组长」只对线上论证行出现。
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from core import browser as browser_helpers
from pages.common import click_row_event, find_row_by_text, wait_table_rows

MODULE_URL = (
    "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyArgument/list.html"
)
MENU_ID = "0000001000007"
OFFLINE_URL_PATTERN = "surveyArgument/offline.html"


class SurveyArgumentPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "调研论证管理", MENU_ID)
        self.frame.locator("#doSearch").wait_for(state="visible", timeout=20000)
        self.frame.wait_for_timeout(1500)

    def search(self, project_name: str) -> None:
        """按项目名搜索并确认目标行已出现（列表快照/外壳布局异常时重新激活模块再搜）。"""
        last_error: Exception | None = None
        for _attempt in range(3):
            browser_helpers.close_all_layers(self.page)
            self.frame = browser_helpers.get_frame(self.page, MODULE_URL)
            if not browser_helpers.content_ready(self.frame):
                # 外壳把模块文档压成 0 宽（DOM 还在但不可交互）：换唯一 nodeId 重新打开
                print("[S13] 模块文档布局异常（body 宽 0），重新激活调研论证管理")
                self.frame = self.session.open_module(MODULE_URL, "调研论证管理",
                                                      f"surveyArgument-{time.time_ns()}")
                browser_helpers.close_all_layers(self.page)
            self.frame.locator("[idname='projectName']").fill(project_name)
            self.frame.click("#doSearch")
            self.page.wait_for_timeout(1500)
            wait_table_rows(self.frame)
            try:
                self.find_row(project_name, timeout_ms=8000)
                return
            except LookupError as exc:
                last_error = exc
                self.page.wait_for_timeout(1000)
        raise last_error if last_error else LookupError(f"调研论证列表未找到 {project_name!r}")

    def find_row(self, project_name: str, timeout_ms: int = 20000):
        return find_row_by_text(self.frame, project_name, timeout_ms=timeout_ms)

    def has_action(self, project_name: str, action_text: str) -> bool:
        row = self.find_row(project_name)
        return row.locator("button", has_text=action_text).count() > 0

    def cell_text(self, project_name: str, field: str) -> str:
        row = self.find_row(project_name)
        cell = row.locator(f'td[data-field="{field}"] .layui-table-cell')
        if cell.count() == 0:
            return ""
        return (cell.inner_text() or "").strip()

    def extract_status_of(self, project_name: str) -> str:
        """抽取状态列：线下恒为「线下论证」；线上才可能有已抽名单/待勾选专家等。"""
        return self.cell_text(project_name, "extractStatus")

    def state_of(self, project_name: str) -> str:
        return self.cell_text(project_name, "state")

    def progress_of(self, project_name: str) -> tuple[int, int]:
        """读人数列：线下是「N 人参加」，线上是「已确认/应抽」。"""
        text = self.cell_text(project_name, "expertCount")
        match = re.search(r"(\d+)\s*(?:/|人参加)", text or "")
        if not match:
            return 0, 0
        if "人参加" in (text or ""):
            return int(match.group(1)), int(match.group(1))
        numbers = re.findall(r"\d+", text or "")
        if len(numbers) >= 2:
            return int(numbers[0]), int(numbers[1])
        return 0, 0

    # ── 线下论证信息（名单 + 报告 + 提交）──────────────────────
    def open_offline_info(self, project_name: str):
        click_row_event(self.page, self.frame, project_name, "offlineInfo")
        frame = browser_helpers.get_frame(self.page, OFFLINE_URL_PATTERN)
        frame.locator("#cancelBtn").wait_for(state="visible", timeout=20000)
        frame.locator("#rosterBody").wait_for(state="attached", timeout=20000)
        return frame

    def fill_offline_roster(self, frame, members: list[tuple[str, str, str]]) -> int:
        """点「添加人员」补足行数，逐行填姓名/部门/电话，并把第一行标记为组长。"""
        rows = frame.locator("#rosterBody tr")
        current = rows.count()
        for _ in range(max(0, len(members) - current)):
            frame.locator("#addRosterRow").click()
            frame.wait_for_timeout(200)
        rows = frame.locator("#rosterBody tr")
        if rows.count() < len(members):
            raise AssertionError(
                f"线下人员名单行数不足：期望 {len(members)}，实际 {rows.count()}"
                "（名单可能已锁定，需查看是否已提交）")
        for index, (name, dept, phone) in enumerate(members):
            row = rows.nth(index)
            row.locator(".op-name").fill(name)
            row.locator(".op-dept").fill(dept)
            row.locator(".op-phone").fill(phone)
        rows.nth(0).locator("input.op-leader").check(force=True)
        frame.wait_for_timeout(300)
        return rows.count()

    def save_offline_roster(self, frame) -> str:
        """点「暂存」保存名单（论证未开始时也可保存；报告区此时只读）。"""
        frame.locator("#saveDraft").click()
        msg = browser_helpers.wait_for_msg(self.page, frame, timeout_ms=15000)
        if not any(word in msg for word in ("名单已保存", "保存成功")):
            raise AssertionError(f"线下人员名单保存未成功：{msg or '无提示信息'}")
        return msg

    def wait_upload_ready(self, frame, timeout_s: int = 90) -> None:
        """等论证开始：后端 canUploadOfflineResult 为真后页面才显示上传区与提交按钮。"""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            submit = frame.locator("#submitResult")
            if submit.count() > 0 and submit.is_visible():
                return
            frame.wait_for_timeout(1000)
        hint = ""
        node = frame.locator("#resultHint")
        if node.count() > 0:
            hint = (node.inner_text() or "").strip()
        raise AssertionError(f"论证开始后上传区仍未开放（未到论证开始时间？）：{hint or '无提示'}")

    def upload_offline_result(self, frame, pdf_path: str) -> None:
        """上传论证报告：WebUploader 的隐藏 input 直接 set_input_files，选中即自动上传。"""
        picker = frame.locator("#resultFileSelect")
        picker.wait_for(state="visible", timeout=20000)
        file_input = frame.locator("#resultFileSelect input[type='file']")
        file_input.wait_for(state="attached", timeout=20000)
        file_input.set_input_files(pdf_path)
        uploaded_name = Path(pdf_path).name
        frame.wait_for_function(
            """(name) => {
                const list = document.querySelector('#resultFileList');
                const text = list ? (list.innerText || '') : '';
                return /已上传/.test(text) && text.indexOf(name) >= 0;
            }""",
            arg=uploaded_name,
            timeout=60000,
        )

    def submit_offline_result(self, frame, timeout_s: int = 40) -> str:
        """点「提交并完成论证」→ 二次确认（提交后锁定）→ 等弹窗关闭，返回页面提示。

        提交成功后页面先弹提示、约 0.6s 后自动关闭弹窗；此时再对 iframe 调
        wait_for_timeout 会报 `Frame was detached`，因此轮询统一用 page。
        """
        frame.locator("#submitResult").click()
        browser_helpers.confirm_dialog(self.page, frame, timeout_ms=30000)
        deadline = time.time() + timeout_s
        msg = ""
        while time.time() < deadline:
            try:
                node = self.page.locator(".layui-layer-msg")
                if node.count() > 0:
                    text = (node.last.inner_text() or "").strip()
                    if text:
                        msg = text
            except Exception:  # noqa: BLE001 - 提示层被销毁等情况忽略
                pass
            if not any(OFFLINE_URL_PATTERN in (f.url or "") for f in self.page.frames):
                if any(word in msg for word in ("失败", "不能", "请先", "错误")):
                    raise AssertionError(f"提交线下论证结果失败：{msg}")
                return msg or "已提交（无提示信息）"
            self.page.wait_for_timeout(300)
        raise AssertionError(f"提交线下论证结果后弹窗未关闭：{msg or '无提示信息'}")
