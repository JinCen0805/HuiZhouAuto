"""「采购需求在线编制」页（S15）：列表编辑 → 文件行选模板编辑 → OnlyOffice 保存并继续 → 推送主任审批。

布局要点（openresty c29222ac，view/procurementRequirement/{index,editDocument,chooseTemplate,onlyofficeDocument}.{html,js}）：
- 列表【编辑】直接开编制页弹窗（不弹模板选择）；模板选择在编制页文件行「选择模板编辑」；
- 编制文件行按政采开关 1~2 行（REQUIREMENT，政采再加 PLAN）；
- OnlyOffice 编辑器弹窗按钮「保存并继续」= force-save → 轮询 status → confirm-save；失败只弹提示不关窗，可重试；
- onlyofficeDocument.html 没有接 onDocumentReady，只有 #onlyofficeLoading 隐藏（不代表文档就绪），
  因此等「弹窗 + 跨域编辑器 frame（/web-apps/apps/…，本地 18099 / 线上 8099 等任意地址）+ 余量」；
- 推送按钮 #submitDocumentBtn（文案“推送主任审批”），二次确认在 top 窗口；成功后 status→16 并进 BT14。
"""
from __future__ import annotations

import time

from core import browser as browser_helpers
from pages.common import READY_TIMEOUT_MS, confirm_or_msg, js_click

MODULE_URL = "/HospitalProcurement/view/procurementRequirement/index.html"
MENU_ID = "approval-requirement-edit"
EDIT_DLG = '[hcui_pop_name="procurementRequirementDocumentEditor"]'
TMPL_DLG = '[hcui_pop_name="procurementRequirementTemplateChooser"]'
OO_DLG = '[hcui_pop_name^="procurementOnlyOffice-"]'
EDIT_URL_PATTERN = "procurementRequirement/editDocument.html"
OO_URL_PATTERN = "procurementRequirement/onlyofficeDocument.html"
GRID = "#requirementApplicationTable + .layui-table-view"
MAIN_ROW = f"{GRID} .layui-table-main tbody tr[data-index]"


class ProcurementRequirementPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "采购需求在线编制", MENU_ID)
        self.frame.locator("#requirementSearchBtn").wait_for(state="visible", timeout=READY_TIMEOUT_MS)

    def search(self, request_code: str) -> None:
        browser_helpers.close_all_layers(self.page)
        self.frame.locator('#requirementSearchForm input[idName="requestCode"]').fill(request_code)
        self.frame.locator("#requirementSearchBtn").click()
        self.frame.wait_for_timeout(1200)

    def find_row(self, request_code: str):
        cell = self.frame.locator('td[data-field="requestCode"] .layui-table-cell',
                                  has_text=request_code)
        row = self.frame.locator(MAIN_ROW).filter(has=cell).first
        row.wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        return row

    def status_of(self, request_code: str) -> str:
        return (self.find_row(request_code).locator('td[data-field="status"] .layui-table-cell')
                .inner_text() or "").strip()

    def open_editor(self, request_code: str):
        self.search(request_code)
        row = self.find_row(request_code)
        blocked = row.locator('[lay-event="blockedEdit"]')
        if blocked.count() > 0:
            raise AssertionError(f"该申请不能编辑需求书：{blocked.first.get_attribute('title')}")
        js_click(row.locator('[lay-event="edit"]'))
        self.page.locator(EDIT_DLG).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        editor = browser_helpers.get_frame(self.page, EDIT_URL_PATTERN)
        editor.locator("#documentWorkbench:not(.is-hidden)").wait_for(timeout=READY_TIMEOUT_MS)
        return editor

    def _open_onlyoffice(self, editor, doc_type: str) -> None:
        """点文件行「选择模板编辑/编辑」，选模板后等 OnlyOffice 弹窗就绪。"""
        button = editor.locator(f'.document-template-edit[data-document-type="{doc_type}"]')
        button.wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        label = (button.inner_text() or "").strip()
        js_click(button)
        if "选择模板" in label:
            self.page.locator(TMPL_DLG).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
            chooser = browser_helpers.get_frame(self.page, "procurementRequirement/chooseTemplate.html")
            rows = chooser.locator("#templateList tr.template-file-row")
            deadline = time.time() + 30
            while rows.count() == 0 and time.time() < deadline:
                chooser.wait_for_timeout(300)
            if rows.count() == 0:
                empty = chooser.locator("#templateEmpty").inner_text()
                raise AssertionError(f"模板列表为空：{empty or '无提示'}")
            rows.first.click()
            self.page.locator(f"{TMPL_DLG} .layui-layer-btn0").click()

        self.page.locator(OO_DLG).wait_for(state="visible", timeout=60000)
        oo = browser_helpers.get_frame(self.page, OO_URL_PATTERN, timeout_ms=60000)
        # DocsAPI.DocEditor 会用 OnlyOffice 跨域 iframe 替换 #onlyoffice-editor 占位 div，
        # 因此等跨域编辑器 frame（/web-apps/apps/…）出现即代表文档已加载；不依赖主机/端口
        deadline = time.time() + 90
        while time.time() < deadline:
            if any("web-apps/apps/" in (f.url or "") and "frameEditorId=" in (f.url or "")
                   for f in self.page.frames):
                break
            self.page.wait_for_timeout(500)
        else:
            err = ""
            try:
                if oo.locator("#onlyofficeError").count() and oo.locator("#onlyofficeError").is_visible():
                    err = oo.locator("#onlyofficeError").inner_text()
            except Exception:  # noqa: BLE001
                pass
            raise AssertionError(f"OnlyOffice 编辑器未加载：{err or '跨域 frame 未出现'}")
        self.page.wait_for_timeout(2500)

    def _save_and_continue(self, editor, doc_type: str = "") -> None:
        """OnlyOffice 弹窗「保存并继续」；失败只弹提示不关窗，可重试。

        单个文件保存成功的判据是该文件行「下载」按钮由 disabled 变为可用（ready），
        不能用 `#workbenchTip` 的「必需文件均已保存」——政采要三份都保存后才变。
        """
        deadline = time.time() + 90
        while time.time() < deadline:
            self.page.locator(f"{OO_DLG} .layui-layer-btn0").click()
            try:
                self.page.locator(OO_DLG).wait_for(state="detached", timeout=45000)
                break
            except Exception:  # noqa: BLE001 - 保存失败会弹提示，等一会重试
                self.page.wait_for_timeout(3000)
        else:
            raise AssertionError("OnlyOffice 保存并继续多次失败（详见页面提示）")
        if doc_type:
            download = editor.locator(
                f'.document-file-download[data-document-type="{doc_type}"]')
            download.wait_for(state="visible", timeout=30000)
            ready_deadline = time.time() + 30
            while time.time() < ready_deadline and download.is_disabled():
                self.page.wait_for_timeout(300)
            if download.is_disabled():
                raise AssertionError(
                    f"文件未确认保存：{doc_type}（下载按钮仍禁用，状态="
                    f"{(editor.locator('#workbenchTip').inner_text() or '')[:120]}）")

    def _submit_and_close(self, editor) -> None:
        editor.locator("#submitDocumentBtn").wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        deadline = time.time() + 20
        while time.time() < deadline and editor.locator("#submitDocumentBtn").is_disabled():
            self.page.wait_for_timeout(300)
        if editor.locator("#submitDocumentBtn").is_disabled():
            raise AssertionError(f"推送按钮不可用：{editor.locator('#workbenchTip').inner_text()}")
        js_click(editor.locator("#submitDocumentBtn"))
        kind, msg = confirm_or_msg(self.page, editor, timeout_ms=10000)
        if kind == "msg":
            raise AssertionError(f"推送主任审批被拦下：{msg}")
        if kind != "confirm":
            raise AssertionError("推送主任审批未出现确认框")
        msg = browser_helpers.wait_for_msg(self.page, editor, timeout_ms=15000)
        if "已推送主任审批" not in msg:
            raise AssertionError(f"推送主任审批未成功：{msg or '无提示信息'}")
        js_click(editor.locator("#closeDocumentBtn"))
        deadline = time.time() + 15
        while time.time() < deadline and self.page.locator(EDIT_DLG).count() > 0:
            self.page.wait_for_timeout(200)
        browser_helpers.close_all_layers(self.page)

    def second_confirm(self, request_code: str) -> str:
        """审计通过待二次确认：列表行【确认并推送主任】→ 确认 → 提示。"""
        self.search(request_code)
        row = self.find_row(request_code)
        button = row.locator("button", has_text="确认并推送主任")
        if button.count() == 0:
            button = row.locator("button", has_text="推送主任审批")
        if button.count() == 0:
            text = row.inner_text()
            raise AssertionError(f"行内没有“确认并推送主任”操作：{text[:200]!r}")
        js_click(button)
        kind, hint = confirm_or_msg(self.page, self.frame, timeout_ms=10000)
        if kind == "msg":
            raise AssertionError(f"二次确认被拦下：{hint}")
        msg = browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=8000)
        if "推送" not in msg and "已提交" not in msg:
            raise AssertionError(f"二次确认未成功：{msg or '无提示信息'}")
        self.search(request_code)
        return self.status_of(request_code)

    def edit_and_submit(self, request_code: str, government: bool | None = None) -> str:
        """编制并推送主任审批；返回列表状态文案。

        2026-12-10 起政采要求三份文件（需求书 + 实施计划 + 项目市场调查表），
        院内（自主）采购仍只有需求书一份。`government` 传 None 时按编制页实际文件行判断
        （`ctx` 里的采购类别在单入口脚本里没写入，不能作为唯一依据）。
        """
        editor = self.open_editor(request_code)
        if government is None:
            government = editor.locator(
                '.document-template-edit[data-document-type="PLAN"]').count() > 0
            print(f"[S15] 编制页文件行判定：{'政府采购（三份）' if government else '院内采购（一份）'}")
        doc_types = ["REQUIREMENT", "PLAN", "MARKET_SURVEY"] if government else ["REQUIREMENT"]
        for doc_type in doc_types:
            self._open_onlyoffice(editor, doc_type)
            self._save_and_continue(editor, doc_type)
            print(f"[S15] 需求文件已保存（OnlyOffice）：{doc_type}")
        self._submit_and_close(editor)
        self.search(request_code)
        return self.status_of(request_code)
