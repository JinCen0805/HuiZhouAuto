"""调研结果管理页（S10）：干事初审 → 提交主任 → 主任一键通过 → 提交结论。"""
from __future__ import annotations

from core import browser as browser_helpers
from pages.common import click_row_event, find_row_by_text, wait_table_rows

MODULE_URL = (
    "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyResult/list.html"
)
MENU_ID = "0000001000006"
DETAIL_URL_PATTERN = "surveyResult/detail.html"


class SurveyResultPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "调研结果管理", MENU_ID)
        self.frame.locator("#doSearch").wait_for(state="visible", timeout=20000)
        self.frame.wait_for_timeout(1500)

    def search(self, project_name: str) -> None:
        browser_helpers.close_all_layers(self.page)
        self.frame.locator("[idname='projectName']").fill(project_name)
        self.frame.click("#doSearch")
        self.frame.wait_for_timeout(1500)
        wait_table_rows(self.frame)

    def find_row(self, project_name: str):
        return find_row_by_text(self.frame, project_name)

    # ── 打开评审详情 ─────────────────────────────────────────
    def open_detail(self, project_name: str):
        click_row_event(self.page, self.frame, project_name, "viewResult")
        frame = browser_helpers.get_frame(self.page, DETAIL_URL_PATTERN)
        frame.locator("#supplierPane").wait_for(state="visible", timeout=20000)
        # 等待供应商列表渲染
        frame.wait_for_function(
            "() => document.querySelectorAll('#supplierPane .supplier-item').length > 0",
            timeout=20000,
        )
        return frame

    # ── 干事：逐家通过 → 提交主任 ────────────────────────────
    def handler_pass_all(self, detail_frame) -> int:
        count = detail_frame.locator("#supplierPane .supplier-item").count()
        passed = 0
        # 供应商详情面板首次点击可能还没渲染出“通过”，多轮兜底直到全部合格。
        for _round in range(3):
            pending = 0
            for index in range(count):
                item = detail_frame.locator("#supplierPane .supplier-item").nth(index)
                text = item.inner_text()
                if "合格" in text:
                    continue
                pending += 1
                item.click()
                pass_btn = detail_frame.locator("#btnPass")
                deadline = 10
                while deadline > 0:
                    if pass_btn.count() > 0 and pass_btn.is_visible():
                        break
                    detail_frame.wait_for_timeout(500)
                    deadline -= 1
                if pass_btn.count() == 0 or not pass_btn.is_visible():
                    continue  # 详情未加载/不允许，交给下一轮
                pass_btn.click()
                browser_helpers.confirm_dialog(self.page, detail_frame)
                detail_frame.wait_for_timeout(1200)
                passed += 1
                print(f"[S10] 供应商 {index + 1}/{count} 初审通过")
            if pending == 0:
                break
            detail_frame.wait_for_timeout(1000)
        return passed

    def submit_to_director(self) -> None:
        """干事提交主任审批：detail 内【提交主任审批】→ 确认框（不再点名选人）。

        2026-12-10 起送审不再指定主任（该归口全部候选主任均可审），前端删除了
        `#pickSurveyDirectorSelect` 选人弹窗，改为统一确认文案后直接提交。
        """
        # 提交按钮在 detail iframe 内；顶部页面可能残留同 id 的隐藏按钮，不能取顶部。
        detail = browser_helpers.get_frame(self.page, DETAIL_URL_PATTERN)
        button = detail.locator("#btnSubmitDirector").last
        button.wait_for(state="visible", timeout=20000)
        button.click()

        # 确认弹窗在 top（文案：确认提交主任审批？提交后本轮审核结论不可再改。）
        browser_helpers.confirm_dialog(self.page, detail)
        self.page.wait_for_timeout(2000)
        detail.wait_for_timeout(1500)

    # ── 主任：一键通过 → 提交评审结论 ────────────────────────
    def director_pass_all(self, detail_frame) -> None:
        pass_all = detail_frame.locator("#btnDirectorPassAll")
        try:
            pass_all.wait_for(state="visible", timeout=15000)
        except Exception:  # noqa: BLE001 - 按钮不可见时给出可读原因，别只抛定位器超时
            hint = ""
            node = detail_frame.locator("#directorHint")
            if node.count() > 0:
                hint = (node.inner_text() or "").strip()
            raise AssertionError(
                "主任评审按钮不可用：【一键通过】未出现，后端 canDirectorReview=false"
                f"（要求当前账号是承办部门主任且归口部门=项目 owner_dept_code）；页面提示：{hint or '（空）'}"
            ) from None
        if pass_all.is_visible() and pass_all.is_enabled():
            pass_all.click()
            browser_helpers.confirm_dialog(self.page, detail_frame)
            detail_frame.wait_for_timeout(1500)
        else:
            print("[S10] 主任【一键通过】已不可点（可能已全部评完），跳过")

    def director_finish(self, detail_frame) -> None:
        finish = detail_frame.locator("#btnDirectorFinish")
        try:
            finish.wait_for(state="visible", timeout=15000)
        except Exception:  # noqa: BLE001 - 按钮不可见时给出可读原因
            raise AssertionError(
                "主任评审按钮不可用：【提交评审结论】未出现（canDirectorReview=false）"
            ) from None
        # 等待按钮可用
        for _ in range(30):
            if finish.is_enabled():
                break
            detail_frame.wait_for_timeout(500)
        finish.click()
        browser_helpers.confirm_dialog(self.page, detail_frame)
        detail_frame.wait_for_timeout(2000)
