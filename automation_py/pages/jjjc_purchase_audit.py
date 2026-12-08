"""纪检平台「采购专项审计」页（S16，纪检侧）：审理 → 保存审计报告 → 提交主任审批 → 主任办理通过。

布局要点（openresty c29222ac，DisciplineInspection/view/purchaseAudit/{index,review,detail,reportEditor}.*）：
- 列表 #auditGrid：行操作 a[lay-event="review"]（审计员“审理/修改审计”）、a[lay-event="handle"]（主任“办理”）；
- 审理弹窗挂在 top（layer iframe review.html）；审理页内部的模板选择/报告编辑器 layer 挂在 **review iframe** 内；
- 审计报告编辑器 iframe = purchaseAudit/reportEditor.html，就绪看 #state 含“可编辑”且 #editor iframe 出现；
  点 #saveReportBtn 后编辑器自动关窗，审理页报告卡变“已保存”；
- 主任办理 iframe = purchaseAudit/detail.html，#directorActionBar.is-visible 出现后填意见并点 #directorPassBtn：
  新 UI 意见框在详情页内（#directorOpinionInput），点通过直接提交并 msg「主任审批通过」；
  旧 UI 点通过后弹 .layui-layer-prompt 填意见再确定。两种都兼容。
  2026-12 起新 UI 还要求先签名（#directorScanSignBtn：手机扫码 / 复用本人常用签名），
  自动化优先复用常用签名，没有可用签名时明确报错。
"""
from __future__ import annotations

import time

from core import browser as browser_helpers
from pages.common import READY_TIMEOUT_MS, confirm_or_msg, js_click

MODULE_URL = "/DisciplineInspection/view/purchaseAudit/index.html"
MENU_ID = "0000064000001"
REVIEW_URL_PATTERN = "purchaseAudit/review.html"
DETAIL_URL_PATTERN = "purchaseAudit/detail.html"
EDITOR_URL_PATTERN = "purchaseAudit/reportEditor.html"
GRID = "#auditGrid + .layui-table-view"
MAIN_ROW = f"{GRID} .layui-table-main tbody tr[data-index]"


class JjjcPurchaseAuditPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "采购专项审计", MENU_ID)
        self.frame.locator("#searchBtn").wait_for(state="visible", timeout=READY_TIMEOUT_MS)

    def search(self, project_name: str) -> None:
        browser_helpers.close_all_layers(self.page)
        self.frame.fill("#projectNameInput", project_name)
        self.frame.click("#searchBtn")
        self.frame.wait_for_timeout(1200)

    def find_row(self, project_name: str):
        cell = self.frame.locator('td[data-field="projectName"] .layui-table-cell',
                                  has_text=project_name)
        row = self.frame.locator(MAIN_ROW).filter(has=cell).first
        row.wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        return row

    def status_of(self, project_name: str) -> str:
        return (self.find_row(project_name)
                .locator('td[data-field="auditStatusName"] .layui-table-cell')
                .inner_text() or "").strip()

    def _row_action(self, project_name: str, event: str):
        row = self.find_row(project_name)
        index = row.get_attribute("data-index")
        fixed = self.frame.locator(
            f'{GRID} .layui-table-fixed-r tbody tr[data-index="{index}"] [lay-event="{event}"]')
        return fixed.first if fixed.count() > 0 else row.locator(f'[lay-event="{event}"]').first

    def review(self, project_name: str, opinion: str) -> str:
        """审理：选/编辑审计报告 → 保存报告 → 填审计意见 → 提交主任审批。

        审计建议数量/单价由页面按后端数据预填（缺省回落报审值），自动化不改动输入框；
        以 #subpackageAmountTotal 出现数字合计作为预填完整信号。
        """
        self.search(project_name)
        js_click(self._row_action(project_name, "review"))
        review = browser_helpers.get_frame(self.page, REVIEW_URL_PATTERN, timeout_ms=30000)
        review.locator("#subpackages tr[data-reserve-row='1']").first.wait_for(
            state="visible", timeout=30000)

        # 审计报告：未生成先选模板，已生成点“编辑”
        choose = review.locator("#chooseTemplateBtn")
        if choose.count() > 0 and choose.first.is_visible():
            js_click(choose)
            picker = review.locator(".layui-layer:has(input[name='auditTemplate'])")
            picker.wait_for(state="visible", timeout=15000)
            picker.locator("input[name='auditTemplate']").first.check(force=True)
            js_click(picker.locator(".layui-layer-btn0"))
        else:
            js_click(review.locator("#reportInfo .report-edit"))

        editor = browser_helpers.get_frame(self.page, EDITOR_URL_PATTERN, timeout_ms=60000)
        # DocsAPI 会用 OnlyOffice 跨域 iframe 替换 #editor 挂载点；就绪看 #state 文案 + 跨域 frame
        # （/web-apps/apps/…，不依赖主机/端口：本地 18099、线上 8099 均可）
        deadline = time.time() + 90
        while time.time() < deadline:
            state_text = editor.locator("#state").inner_text() or ""
            has_ds_frame = any("web-apps/apps/" in (f.url or "")
                               and "frameEditorId=editor" in (f.url or "")
                               for f in self.page.frames)
            if "可编辑" in state_text and has_ds_frame:
                break
            self.page.wait_for_timeout(500)
        else:
            raise AssertionError(f"OnlyOffice 审计报告编辑器未就绪：{(editor.locator('#state').inner_text() or '')[:120]}")
        self.page.wait_for_timeout(1500)
        js_click(editor.locator("#saveReportBtn"))
        deadline = time.time() + 90
        while time.time() < deadline:
            if not any(EDITOR_URL_PATTERN in f.url for f in self.page.frames):
                break
            self.page.wait_for_timeout(300)
        deadline = time.time() + 60
        while time.time() < deadline:
            if "已保存" in (review.locator("#reportInfo").inner_text() or ""):
                break
            self.page.wait_for_timeout(500)
        else:
            raise AssertionError("审计报告保存后仍未显示已保存")

        # 审计建议金额合计有数字 → 页面已预填完整（不修改数量/单价）
        total_text = review.locator("#subpackageAmountTotal").inner_text() or ""
        if "请完整填写" in total_text:
            raise AssertionError(f"审计建议数量/单价预填不完整：{total_text.strip()[:120]}")
        review.fill("#auditOpinion", opinion)

        js_click(review.locator("#saveBtn"))
        msg = browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=30000)
        if "审理结果保存成功" not in msg:
            raise AssertionError(f"提交主任审批未成功：{msg or '无提示信息'}")
        self.page.wait_for_timeout(1000)
        browser_helpers.close_all_layers(self.page)
        self.search(project_name)
        return self.status_of(project_name)

    def pass_director(self, project_name: str, opinion: str = "自动化测试-审计通过") -> str:
        """主任办理通过：意见填详情页（新 UI）或 prompt（旧 UI），再点【通过】。"""
        self.search(project_name)
        js_click(self._row_action(project_name, "handle"))
        detail = browser_helpers.get_frame(self.page, DETAIL_URL_PATTERN, timeout_ms=30000)
        detail.locator("#directorActionBar.is-visible").wait_for(state="visible", timeout=30000)
        self._fill_director_opinion(detail, opinion)
        js_click(detail.locator("#directorPassBtn"))
        msg = self._collect_director_result(opinion)
        if "请先完成签名" in msg:
            msg = self._reuse_director_signature(detail, opinion)
        if "主任审批通过" not in msg:
            raise AssertionError(f"主任审批未成功：{msg or '无提示信息'}")
        self.page.wait_for_timeout(800)
        browser_helpers.close_all_layers(self.page)
        self.search(project_name)
        return self.status_of(project_name)

    @staticmethod
    def _fill_director_opinion(detail, opinion: str) -> None:
        """新 UI 意见框在详情页内；旧 UI 没有该框，靠点通过后的 prompt 收集。"""
        box = detail.locator("#directorOpinionInput")
        if box.count() > 0:
            box.fill(opinion)

    def _collect_director_result(self, opinion: str, timeout_s: int = 20) -> str:
        """兼容两种主任通过交互并返回提示文案。

        - 旧 UI：点【通过】→ 弹 .layui-layer-prompt 填意见 → 确定；
        - 新 UI：点【通过】→ 直接用页面内意见提交 → msg「主任审批通过」。
        """
        prompt = self.page.locator(".layui-layer-prompt")
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if prompt.count() > 0 and prompt.first.is_visible():
                prompt.first.locator(".layui-layer-input").fill(opinion)
                js_click(prompt.first.locator(".layui-layer-btn0"))
                return browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=20000)
            msg = self.page.locator(".layui-layer-msg")
            if msg.count() > 0:
                return (msg.last.inner_text() or "").strip()
            self.page.wait_for_timeout(300)
        return browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=5000)

    def _reuse_director_signature(self, detail, opinion: str) -> str:
        """新 UI 要求先签名：复用本人常用签名后重试【通过】；没有常用签名需手机扫码，自动化不支持。"""
        sign_btn = detail.locator("#directorScanSignBtn")
        if sign_btn.count() == 0:
            raise AssertionError("主任审批要求先签名，但详情页没有“扫码签名”入口")
        js_click(sign_btn)
        reuse = self.page.locator(
            "a.layui-layer-btn0, a.layui-layer-btn1, a.layui-layer-btn2").filter(has_text="复用签名")
        deadline = time.time() + 15
        while time.time() < deadline:
            if reuse.count() > 0:
                js_click(reuse.first)
                break
            self.page.wait_for_timeout(300)
        else:
            raise AssertionError("主任审批要求先签名，但未出现“复用签名”选项（需手机扫码，自动化暂不支持）")
        self.page.wait_for_timeout(800)
        js_click(detail.locator("#directorPassBtn"))
        return self._collect_director_result(opinion, timeout_s=10)
