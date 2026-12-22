"""调研项目管理页（S06/S07）：完善调研信息 → 编辑公告并提交主任审核 → 设置时间发布。"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from core import browser as browser_helpers
from pages.common import click_row_event, find_row_by_text, wait_table_rows

MODULE_URL = (
    "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyProject/list.html"
)
MENU_ID = "0000001000001"
EDIT_URL_PATTERN = "surveyProject/edit.html"
NOTICE_URL_PATTERN = "surveyProject/notice.html"
SET_TIME_URL_PATTERN = "surveyProject/setTime.html"


def fmt_time(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def survey_time_window(end_minutes: float = 7 * 24 * 60,
                       start_hours_ago: float = 1) -> tuple[str, str]:
    """调研起止时间：开始=若干小时前（触发立即发布），结束=若干分钟后。

    end_minutes 决定征集截止时间：结果审查要求“征集截止后”才能审核，
    因此自动化/验收测试常把截止时间设短（如 1.5 分钟）来快速进入待审批状态。
    """
    now = datetime.now()
    return fmt_time(now - timedelta(hours=start_hours_ago)), \
        fmt_time(now + timedelta(minutes=end_minutes))


class SurveyProjectPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "调研项目管理", MENU_ID)
        save_btn = self.frame.locator("#doSearch")
        save_btn.wait_for(state="visible", timeout=20000)
        self.frame.wait_for_timeout(1500)

    # ── 列表 ─────────────────────────────────────────────────
    def search(self, project_name: str) -> None:
        browser_helpers.close_all_layers(self.page)
        field = self.frame.locator("[idname='projectName']")
        field.fill(project_name)
        self.frame.click("#doSearch")
        self.frame.wait_for_timeout(1500)
        wait_table_rows(self.frame)

    def find_row(self, project_name: str):
        return find_row_by_text(self.frame, project_name)

    def state_of(self, project_name: str) -> str:
        """读列表“状态”列文案（state 字段，供应商角色下显示参与情况）。"""
        row = self.find_row(project_name)
        cell = row.locator('td[data-field="state"] .layui-table-cell')
        if cell.count() == 0:
            return ""
        return (cell.inner_text() or "").strip()

    def has_action(self, project_name: str, action_text: str) -> bool:
        row = self.find_row(project_name)
        return row.locator("button", has_text=action_text).count() > 0

    # ── S06 完善调研信息 ──────────────────────────────────────
    def open_edit(self, project_name: str):
        click_row_event(self.page, self.frame, project_name, "edit")
        return browser_helpers.get_frame(self.page, EDIT_URL_PATTERN)

    def wait_edit_ready(self, edit_frame, project_name: str = "", timeout_ms: int = 30000) -> str:
        """等「完善调研信息」弹窗的 getOneById 详情回填完成，再开始填表。

        详情回调会整体覆盖表单（`fillFormByIdName` + 单独覆盖 handlerPhone + 重建评审指标），
        若在回填前填表，晚到的回调会把「联系电话/项目概况」等清空，点保存被前端校验拦住
        （提示「请填写联系电话」），弹窗不关闭、列表也不会出现「编辑公告」。
        本地响应通常在填表前就回填完，线上网络慢时（实测详情回调晚于弹窗出现约 130ms）必现。
        返回详情里的项目名称。
        """
        edit_frame.wait_for_function(
            """() => {
                const el = document.querySelector("[idname='projectName']");
                return !!el && (el.value || '').trim().length > 0;
            }""",
            timeout=timeout_ms,
        )
        actual = (edit_frame.locator("[idname='projectName']").input_value() or "").strip()
        if project_name and actual != project_name:
            raise AssertionError(
                f"调研信息弹窗详情与项目名称不一致：期望 {project_name!r}，实际 {actual!r}")
        return actual

    def fill_edit(self, edit_frame, indicators: list[tuple[str, str, str]] | None = None,
                  project_name: str = "") -> None:
        """填写调研信息：联系电话/项目概况 + 评审指标（质量安全指标，合计至少一条）。

        2026-12-10 市场调研一期改造后，「调研开始/结束时间」已从本弹窗移除，
        改由 S07「设置时间」弹窗（setTime.html）在公告主任审核通过后填写，
        这里再填 startTime/endTime 会因元素不存在直接超时。
        填表前先等详情回填完成（见 `wait_edit_ready`），否则晚到的回填会覆盖已填内容。
        """
        self.wait_edit_ready(edit_frame, project_name)
        edit_frame.locator("[idname='handlerPhone']").wait_for(state="visible", timeout=15000)
        edit_frame.fill("[idname='handlerPhone']", "13800138000")
        edit_frame.fill("[idname='projectSummary']",
                        "自动化测试调研项目概况：用于验证采购前置流程自动化。")

        # 三类指标各新增一条（质量=1 / 安全=2 / 技术=3；后端只要求合计 ≥1 条）
        rows = indicators or [
            ("1", "质量指标", "产品应符合国家及行业质量标准。"),
            ("2", "安全指标", "产品应满足医院安全使用要求。"),
            ("3", "技术指标", "产品技术参数应满足科室使用需求。"),
        ]
        for type_code, name, rule in rows:
            edit_frame.locator(f".index-tab[data-type='{type_code}']").click()
            edit_frame.wait_for_timeout(300)
            edit_frame.locator(".index-add").click()
            edit_frame.wait_for_timeout(500)
            pane = edit_frame.locator(f".index-pane.active .index-table[data-type='{type_code}']")
            pane.locator(".idx-name").last.fill(name)
            pane.locator(".idx-rule").last.fill(rule)
        edit_frame.wait_for_timeout(300)

    def save_edit(self) -> None:
        """点「保存」，以编辑 iframe 关闭作为保存生效信号；未关闭时带页面提示直接报错。

        早期实现只等 30s 再进列表轮询，被前端校验拦下时拿不到原因，只会看到
        「列表未出现编辑公告」这种二手错误（线上 S06 曾因此两连败）。
        """
        save_button = self.page.locator(".layui-layer-btn a", has_text="保存").last
        save_button.wait_for(state="visible", timeout=10000)
        save_button.click()
        # 等待编辑 iframe 关闭
        for _ in range(60):
            if not any(EDIT_URL_PATTERN in f.url for f in self.page.frames):
                return
            self.page.wait_for_timeout(500)
        message = self._visible_layer_message()
        raise AssertionError(
            "调研信息保存未生效：点击保存后编辑弹窗未关闭"
            + (f"，页面提示：{message}" if message else "（页面无可见提示）"))

    def _visible_layer_message(self) -> str:
        """读取当前可见的 Layui 消息/弹窗文案（仅用于失败诊断）。"""
        for selector in (".layui-layer-msg:visible",
                         ".layui-layer-dialog:visible .layui-layer-content:visible",
                         ".layui-layer-content:visible"):
            try:
                locator = self.page.locator(selector)
                if locator.count() > 0:
                    text = (locator.last.inner_text() or "").strip()
                    if text:
                        return text[:300]
            except Exception:  # noqa: BLE001 - 诊断信息读不到不影响主流程
                continue
        return ""

    # ── S07 编辑公告 / 主任审核 / 设置时间发布 ──────────────
    def _click_layer_button(self, text: str, timeout_ms: int = 15000) -> None:
        """点顶层 layer 弹窗按钮（**精确**文案匹配）。

        「编辑公告」弹窗的按钮是 保存 / 保存并提交主任审核 / 关闭，子串匹配「保存」
        会命中最长的「保存并提交主任审核」，因此必须整串精确匹配。
        """
        pattern = re.compile(r"^\s*" + re.escape(text) + r"\s*$")
        button = self.page.locator(".layui-layer-btn a", has_text=pattern).last
        button.wait_for(state="visible", timeout=timeout_ms)
        button.click()

    def open_notice(self, project_name: str):
        click_row_event(self.page, self.frame, project_name, "editNotice")
        frame = browser_helpers.get_frame(self.page, NOTICE_URL_PATTERN)
        self.wait_notice_ready(frame)
        return frame

    def wait_notice_ready(self, notice_frame, timeout_ms: int = 30000) -> None:
        """等待公告模板套用完成（标题 + 富文本内容非空）。"""
        notice_frame.wait_for_function(
            """() => {
                const title = document.querySelector('#bullentTitle');
                if (!title || !title.value.trim()) return false;
                if (window.bulletinEditor && typeof window.bulletinEditor.getContentTxt === 'function') {
                    return window.bulletinEditor.getContentTxt().trim().length > 0;
                }
                const content = document.querySelector('#bullentContent');
                return !!content && (content.value || '').replace(/<[^>]+>/g, '').trim().length > 0;
            }""",
            timeout=timeout_ms,
        )

    def submit_notice_for_audit(self) -> str:
        """「编辑公告」弹窗点【保存并提交主任审核】→ 确认 → 返回页面提示。

        2026-12-10 起提交入口从列表行移进公告弹窗（先保存公告再起 BT26 主任审核流程），
        列表状态随之进入「待主任审核内容」（state=13）。
        """
        self._click_layer_button("保存并提交主任审核")
        browser_helpers.confirm_dialog(self.page, None)
        self.page.wait_for_timeout(2000)
        return browser_helpers.wait_for_msg(self.page, None, timeout_ms=8000)

    def approve_notice_audit(self, project_name: str) -> str:
        """主任侧：行内【审核调研公告】→【审核通过】→ 确认，返回页面提示。

        按钮只在 state=13 且角色为承办部门主任（HANDLING_DEPT_DIRECTOR）时出现；
        通过后状态进入「待发布调研公告」（state=3）。
        """
        click_row_event(self.page, self.frame, project_name, "directorAuditNotice")
        self._click_layer_button("审核通过")
        browser_helpers.confirm_dialog(self.page, None)
        self.page.wait_for_timeout(2000)
        return browser_helpers.wait_for_msg(self.page, None, timeout_ms=8000)

    def set_time_and_publish(self, project_name: str, start: str, end: str) -> str:
        """行内【设置时间】→ setTime 弹窗填起止时间 →【发布】→ 确认，返回页面提示。

        开始时间已过 → 立即发布（mode=IMMEDIATE）；否则定时发布由后端定时任务扫描。
        """
        click_row_event(self.page, self.frame, project_name, "setTime")
        frame = browser_helpers.get_frame(self.page, SET_TIME_URL_PATTERN)
        frame.locator("#startTime").wait_for(state="visible", timeout=20000)
        frame.wait_for_function("() => typeof window.buildSurveyTimes === 'function'", timeout=10000)
        frame.fill("#startTime", start)
        frame.fill("#endTime", end)
        self._click_layer_button("发布")
        browser_helpers.confirm_dialog(self.page, None)
        self.page.wait_for_timeout(2000)
        return browser_helpers.wait_for_msg(self.page, None, timeout_ms=8000)

    # ── 供应商侧：参与调研 / 提交响应 ─────────────────────────
    def open_participate(self, project_name: str):
        """供应商在列表点“参与调研”，返回 participate.html iframe。"""
        click_row_event(self.page, self.frame, project_name, "participate")
        frame = browser_helpers.get_frame(self.page, "surveyProject/participate.html")
        frame.locator("#replyFileSelect").wait_for(state="visible", timeout=15000)
        return frame

    def supplier_display_name(self) -> str:
        """顶栏企业名称（供应商角色 #system_username 的 title=legalName）。

        登录账号只是账号名。取不到企业名称时退回账号，避免文件名缺前缀。
        """
        node = self.page.locator("#system_username")
        if node.count() > 0:
            title = (node.first.get_attribute("title") or "").strip()
            if title:
                return title
            text = (node.first.inner_text() or "").strip().rstrip(".")
            if text:
                return text
        return self.session.username

    def fill_supplier_reply(self, reply_frame, pdf_path: str,
                            tech_items: list[tuple[str, str, str]] | None = None) -> None:
        """上传响应文件（等待“已上传”）+ 填技术参数 + 特殊说明。"""
        file_input = reply_frame.locator("#replyFileSelect input[type='file']")
        file_input.wait_for(state="attached", timeout=15000)
        file_input.set_input_files(pdf_path)

        # 部分环境需要手动点“上传”；先尝试，再等列表出现“已上传”
        upload_btn = reply_frame.locator("#replyFileUploadBtn")
        if upload_btn.count() > 0 and upload_btn.is_visible():
            upload_btn.click()
        uploaded_name = Path(pdf_path).name
        reply_frame.wait_for_function(
            """(name) => {
                const list = document.querySelector('#replyFileList');
                const text = list ? (list.innerText || '') : '';
                return /已上传/.test(text) && text.indexOf(name) >= 0;
            }""",
            arg=uploaded_name,
            timeout=60000,
        )

        tech = tech_items or [
            ("1", "注射泵流量精度", "流量精度应在 ±3% 以内。"),
            ("2", "电气安全", "符合医用电气设备安全通用要求。"),
        ]
        # 2026-12-14 起货物类（bussinessType=D01）供应商技术参数每行必填品牌/规格/型号
        # （前端校验「货物类调研第N行必须填写品牌、规格、型号」+ 后端同口径）；
        # 三列只在货物类显示（表加 show-goods 类），非货物类不填。
        goods = reply_frame.locator(".tech-table.show-goods").count() > 0
        # 确保有行；逐行填写
        for index, (nature, name, detail) in enumerate(tech):
            if index > 0:
                reply_frame.locator("#btnAddTechRow").click()
                reply_frame.wait_for_timeout(200)
            reply_frame.locator(".js-nature").nth(index).select_option(nature)
            reply_frame.locator(".js-name").nth(index).fill(name)
            reply_frame.locator(".js-tech").nth(index).fill(detail)
            if goods:
                reply_frame.locator(".js-brand").nth(index).fill("测试品牌")
                reply_frame.locator(".js-spec").nth(index).fill("标准规格")
                reply_frame.locator(".js-model").nth(index).fill("TEST-MODEL-01")
        reply_frame.locator("#specialRemark").fill("自动化测试响应：满足调研公告要求。")

    def submit_supplier_reply(self) -> None:
        """点击弹窗“提交”→ 确认盖章提示，等待弹窗关闭。"""
        button = self.page.locator(".layui-layer-btn a", has_text="提交").last
        button.wait_for(state="visible", timeout=10000)
        button.click()
        browser_helpers.confirm_dialog(self.page, None)
        for _ in range(60):
            if not any("surveyProject/participate.html" in f.url for f in self.page.frames):
                break
            self.page.wait_for_timeout(500)
