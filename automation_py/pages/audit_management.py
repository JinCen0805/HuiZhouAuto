"""「审计管理」页（S16，HP 侧）：编辑送审报告（OnlyOffice）→ 推送主任复核 → 主任复核 → 推送审计。

布局要点（openresty c29222ac，view/auditManagement/{index,draftWorkflow}.{html,js}）：
- 列表行按钮：承办干事 writeReport(编辑送审报告)/submitDraft(推送主任复核)、主任 review(复核)/push(推送审计)；
- 编辑送审报告弹窗 [hcui_pop_name="auditDraftReportDialog"]：选模板 #draftTemplateRows radio → #draftOpen
  → 打开第二个弹窗 [hcui_pop_name^="auditDraftOnlyOfficeDialog_"]（iframe 同为 draftWorkflow，mode=editor）；
- 报告编辑器就绪信号：#draftSave 由 disabled 变 enabled（OnlyOffice onDocumentReady）；保存成功后
  top 提示“审计报告已保存”并自动关窗；
- 主任复核弹窗 [hcui_pop_name="auditDraftReviewDialog"]：#draftApprove enabled 后点“确定”通过；
- 推送审计弹窗（top，非 iframe）：.layui-layer.audit-auditor-layer → radio input[name=auditPushAuditor]
  → .layui-layer-btn0 确定；附带需求书 #attachRequirementDocCheck 默认不勾（最小路径）。
"""
from __future__ import annotations

import time

from core import browser as browser_helpers
from pages.common import READY_TIMEOUT_MS, confirm_or_msg, js_click

MODULE_URL = "/HospitalProcurement/view/auditManagement/index.html"
MENU_ID = "approval-audit-management"
WRITE_DLG = '[hcui_pop_name="auditDraftReportDialog"]'
OO_DLG = '[hcui_pop_name^="auditDraftOnlyOfficeDialog_"]'
REVIEW_DLG = '[hcui_pop_name="auditDraftReviewDialog"]'
GRID = "#auditTable + .layui-table-view"
MAIN_ROW = f"{GRID} .layui-table-main tbody tr[data-index]"


class AuditManagementPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "审计管理", MENU_ID)
        self.frame.locator("#auditSearchBtn").wait_for(state="visible", timeout=READY_TIMEOUT_MS)

    def search(self, project_name: str) -> None:
        browser_helpers.close_all_layers(self.page)
        self.frame.locator('#auditSearchForm input[idName="projectName"]').fill(project_name)
        self.frame.locator("#auditSearchBtn").click()
        self.frame.wait_for_timeout(1200)

    def find_row(self, project_name: str):
        cell = self.frame.locator('td[data-field="projectName"] .layui-table-cell',
                                  has_text=project_name)
        row = self.frame.locator(MAIN_ROW).filter(has=cell).first
        row.wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        return row

    def status_of(self, project_name: str) -> str:
        return (self.find_row(project_name).locator('td[data-field="auditStatus"] .layui-table-cell')
                .inner_text() or "").strip()

    @staticmethod
    def _wait_enabled(locator, page, timeout_s: int = 120) -> None:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if locator.count() > 0 and locator.is_enabled():
                return
            page.wait_for_timeout(1000)
        raise AssertionError("按钮在超时内仍未就绪（OnlyOffice 可能未加载完成）")

    def write_report_and_save(self, project_name: str) -> None:
        """【编辑送审报告】→ 选模板/编辑已有报告 → 等编辑器就绪 → 保存报告。"""
        self.search(project_name)
        row = self.find_row(project_name)
        blocked = row.locator('[lay-event="blockedWriteReport"]')
        if blocked.count() > 0:
            raise AssertionError(f"不能编辑送审报告：{blocked.first.get_attribute('title')}")
        js_click(row.locator('[lay-event="writeReport"]'))

        self.page.locator(WRITE_DLG).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        tpl = self.page.frame_locator(f"{WRITE_DLG} iframe")
        tpl.locator("#draftState").wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        deadline = time.time() + 30
        while time.time() < deadline:
            state = tpl.locator("#draftState").inner_text() or ""
            if state and "正在加载" not in state:
                break
            self.page.wait_for_timeout(500)

        edit_btn = tpl.locator("#draftSelectedReportRows button[data-action='edit']")
        if edit_btn.count() > 0 and edit_btn.first.is_visible():
            js_click(edit_btn)
        else:
            radios = tpl.locator("#draftTemplateRows input[name='draftTemplate']")
            deadline = time.time() + 20
            while radios.count() == 0 and time.time() < deadline:
                self.page.wait_for_timeout(500)
            if radios.count() == 0:
                raise AssertionError("没有可用的审计报告模板")
            radios.first.check(force=True)
            js_click(tpl.locator("#draftOpen"))

        self.page.locator(OO_DLG).wait_for(state="visible", timeout=60000)
        ed = self.page.frame_locator(f"{OO_DLG} iframe")
        ed.locator("#draftEditorArea").wait_for(state="visible", timeout=30000)
        save = ed.locator("#draftSave")
        self._wait_enabled(save, self.page, timeout_s=120)
        save.click()
        msg = browser_helpers.wait_for_msg(self.page, None, timeout_ms=90000)
        if "审计报告已保存" not in msg:
            raise AssertionError(f"审计报告保存未成功：{msg or '无提示信息'}")
        deadline = time.time() + 20
        while time.time() < deadline and self.page.locator(OO_DLG).count() > 0:
            self.page.wait_for_timeout(200)
        browser_helpers.close_all_layers(self.page)

    def submit_to_director(self, project_name: str) -> str:
        """【推送主任复核】→ 确认；返回列表状态文案（主任复核中）。"""
        self.search(project_name)
        row = self.find_row(project_name)
        blocked = row.locator('[lay-event="blockedSubmitDraft"]')
        if blocked.count() > 0:
            raise AssertionError(f"不能推送主任复核：{blocked.first.get_attribute('title')}")
        js_click(row.locator('[lay-event="submitDraft"]'))
        kind, msg = confirm_or_msg(self.page, self.frame, timeout_ms=10000)
        if kind == "msg":
            raise AssertionError(f"推送主任复核被拦下：{msg}")
        if kind != "confirm":
            raise AssertionError("推送主任复核未出现确认框")
        msg = browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=15000)
        if "已提交承办部门主任复核" not in msg:
            raise AssertionError(f"推送主任复核未成功：{msg or '无提示信息'}")
        self.search(project_name)
        return self.status_of(project_name)

    def review_pass(self, project_name: str) -> str:
        """主任【复核】→ 等报告加载完 → 点“确定”通过。"""
        self.search(project_name)
        row = self.find_row(project_name)
        blocked = row.locator('[lay-event="blockedReview"]')
        if blocked.count() > 0:
            raise AssertionError(f"不能复核：{blocked.first.get_attribute('title')}")
        js_click(row.locator('[lay-event="review"]'))
        self.page.locator(REVIEW_DLG).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        rev = self.page.frame_locator(f"{REVIEW_DLG} iframe")
        approve = rev.locator("#draftApprove")
        approve.wait_for(state="visible", timeout=30000)
        self._wait_enabled(approve, self.page, timeout_s=120)
        approve.click()
        msg = browser_helpers.wait_for_msg(self.page, None, timeout_ms=30000)
        if "复核通过" not in msg:
            raise AssertionError(f"主任复核未成功：{msg or '无提示信息'}")
        browser_helpers.close_all_layers(self.page)
        self.search(project_name)
        return self.status_of(project_name)

    def push_audit(self, project_name: str, auditor_user_id: str = "",
                   auditor_keyword: str = "") -> str:
        """主任【推送审计】→ 选审计员（可按 userId 或候选文案关键字）→ 确定。"""
        self.search(project_name)
        row = self.find_row(project_name)
        blocked = row.locator('[lay-event="blockedPush"]')
        if blocked.count() > 0:
            raise AssertionError(f"不能推送审计：{blocked.first.get_attribute('title')}")
        js_click(row.locator('[lay-event="push"]'))
        picker = self.page.locator(".layui-layer.audit-auditor-layer")
        # 2026-12-09 起：审计部退回后再推送会沿用原审计员，命中候选时**不弹选择框**，
        # 直接提交并提示「已推送审计」；两种分支都要兼容。
        deadline = time.time() + READY_TIMEOUT_MS / 1000
        while time.time() < deadline:
            if picker.count() > 0 and picker.first.is_visible():
                break
            node = self.page.locator(".layui-layer-msg")
            if node.count() > 0:
                message = (node.last.inner_text() or "").strip()
                if "已推送审计" in message:
                    print(f"[S16] 推送审计提示：{message}（沿用原审计员，未弹选择框）")
                    self.search(project_name)
                    return self.status_of(project_name)
            self.page.wait_for_timeout(300)
        else:
            raise AssertionError("推送审计后既未弹审计员选择框，也未提示已推送审计")
        radios = picker.locator('input[name="auditPushAuditor"]')
        deadline = time.time() + 15
        while radios.count() == 0 and time.time() < deadline:
            self.page.wait_for_timeout(300)
        if radios.count() == 0:
            raise AssertionError("推送审计弹窗没有审计员候选")
        # 候选卡片可能位于弹层滚动区外，用原生 click 触发；可按 userId 或卡片文案精确选人
        chosen = radios
        if auditor_user_id:
            by_value = picker.locator(f'input[name="auditPushAuditor"][value="{auditor_user_id}"]')
            if by_value.count() == 0:
                raise AssertionError(f"推送审计弹窗没有审计员 {auditor_user_id}")
            chosen = by_value
        elif auditor_keyword:
            options = picker.evaluate(
                """(kw) => Array.from(document.querySelectorAll(
                        '.layui-layer.audit-auditor-layer input[name="auditPushAuditor"]'))
                    .map((el, i) => ({i, value: el.value,
                        text: ((el.closest('label, .auditor-card, .layui-form-radio, div') || {}).innerText || '')}))""",
                auditor_keyword)
            hit = next((o for o in options if auditor_keyword in (o.get("text") or "")), None)
            if hit is None:
                texts = [o.get("text") for o in options]
                raise AssertionError(f"推送审计弹窗候选里没有 {auditor_keyword!r}：{texts}")
            chosen = radios.nth(hit["i"])
        js_click(chosen)
        js_click(picker.locator(".layui-layer-btn0"))
        msg = browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=15000)
        if "已推送审计" not in msg:
            raise AssertionError(f"推送审计未成功：{msg or '无提示信息'}")
        self.search(project_name)
        return self.status_of(project_name)
