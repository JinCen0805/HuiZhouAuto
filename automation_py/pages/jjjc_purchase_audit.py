"""纪检平台「采购专项审计」页（S16，纪检侧）：主审提交复核 → 复核审计员通过 → 主任办理通过。

布局要点（openresty c29222ac，DisciplineInspection/view/purchaseAudit/{index,review,detail,reportEditor}.*）：
- 列表 #auditGrid：行操作 a[lay-event="review"]（主审“审理/修改审计”）、a[lay-event="reviewer"]（复核人“复核办理”，
  仅 reviewerUserId=当前用户且状态 6 待审计复核时出现）、a[lay-event="handle"]（主任“办理”）；
- 状态文案（后端 auditStatusName）：1 待审理 / 6 待审计复核 / 2 待主任审批 / 3 已通过 / 4 已退回 /
  5 主任驳回待修改 / 7 复核驳回待修改；
- 主审审理页（mode=auditor）：必须选复核审计员 #reviewerUserId，填审计意见 + 审计员签名，
  提交后提示「已提交复核」；
- 复核页（review.html?mode=reviewer）：复核意见 + 复核人签名，提交后提示「已提交主任审批」，
  此时才有 #rejectReviewBtn（驳回主审）；
- 审理弹窗挂在 top（layer iframe review.html）；审理页内部的模板选择/报告编辑器 layer 挂在 **review iframe** 内；
  2026-12-08 起审理页新增「审计员签名」（#auditorScanSignBtn）：提交前必须复用常用签名或手机扫码手写，
  否则前端拦下「请先完成审计员签名」。自动化优先复用；没有常用签名时用第二个标签页打开
  directorScanSign.html?token=… 模拟手写（token 来自页面自身的 signQr 响应）；
- 审计报告编辑器 iframe = purchaseAudit/reportEditor.html，就绪看 #state 含“可编辑”且 #editor iframe 出现；
  点 #saveReportBtn 后编辑器自动关窗，审理页报告卡变“已保存”；
- 主任办理 iframe = purchaseAudit/detail.html，#directorActionBar.is-visible 出现后填意见并点 #directorPassBtn：
  新 UI 意见框在详情页内（#directorOpinionInput），点通过直接提交并 msg「主任审批通过」；
  旧 UI 点通过后弹 .layui-layer-prompt 填意见再确定。两种都兼容。
  2026-12 起新 UI 还要求先签名（#directorScanSignBtn：手机扫码 / 复用本人常用签名），
  自动化优先复用常用签名，没有则在本机开扫码页模拟手写（见 `_ensure_signature`）。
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

    def review(self, project_name: str, opinion: str, reviewer_keyword: str = "") -> str:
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

        # 2026-12-08 起：主审必须指定复核审计员，提交审理还要求“审计员签名”，
        # 未选/未签会被前端分别拦下「请选择复核审计员」「请先完成审计员签名」
        self._select_reviewer(review, reviewer_keyword)
        self._ensure_auditor_signature(review)

        js_click(review.locator("#saveBtn"))
        msg = browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=30000)
        # 新版文案是「已提交复核」，旧版是「审理结果保存成功」
        if not any(word in msg for word in ("已提交复核", "审理结果保存成功")):
            raise AssertionError(f"主审提交未成功：{msg or '无提示信息'}")
        self.page.wait_for_timeout(1000)
        browser_helpers.close_all_layers(self.page)
        self.search(project_name)
        return self.status_of(project_name)

    @staticmethod
    def _select_reviewer(review, keyword: str = "") -> None:
        """选复核审计员：优先按文案关键字匹配候选，没有就用第一个候选。"""
        select = review.locator("#reviewerUserId")
        if select.count() == 0:
            return  # 旧版没有这一步

        def candidates() -> list[tuple[str, str]]:
            options = select.locator("option")
            pairs: list[tuple[str, str]] = []
            for i in range(options.count()):
                value = options.nth(i).get_attribute("value") or ""
                if value:
                    pairs.append((value, (options.nth(i).inner_text() or "").strip()))
            return pairs

        deadline = time.time() + 20
        pairs: list[tuple[str, str]] = []
        while time.time() < deadline:
            pairs = candidates()
            if pairs:
                break
            review.wait_for_timeout(300)
        else:
            raise AssertionError("复核审计员下拉一直没有候选（auditorCandidates 为空？）")
        index = next((i for i, (_v, text) in enumerate(pairs) if keyword and keyword in text), 0)
        value, text = pairs[index]
        select.select_option(value=value)
        print(f"[S16] 复核审计员：{text}")

    def reviewer_pass(self, project_name: str, opinion: str = "自动化测试复核意见：同意") -> str:
        """复核审计员：列表【复核办理】→ 复核意见 + 复核人签名 → 提交主任审批。"""
        self.search(project_name)
        try:
            button = self._row_action(project_name, "reviewer")
        except Exception as exc:  # noqa: BLE001 - 行不存在/超时都转成可读原因
            hint = ""
            try:
                empty = self.frame.locator(".layui-none")
                if empty.count() > 0:
                    hint = (empty.first.inner_text() or "").strip()
            except Exception:  # noqa: BLE001
                pass
            raise AssertionError(
                f"复核审计员列表看不到本单/没有【复核办理】按钮（{type(exc).__name__}：{str(exc)[:80]}）"
                f"{'；列表提示：' + hint if hint else ''}。"
                "请确认：① 本单 reviewerUserId 是否为当前账号（复核审计员）；"
                "② 本地复核审计员的登录 key 是否已同步 Redis DB7（登出重进或重启栈后需重新同步）。"
            ) from None
        js_click(button)
        review = browser_helpers.get_frame(self.page, REVIEW_URL_PATTERN, timeout_ms=30000)
        review.locator("#auditOpinion").wait_for(state="visible", timeout=30000)
        review.locator("#rejectReviewBtn").wait_for(state="visible", timeout=20000)  # 复核模式标志
        self.page.wait_for_timeout(1200)
        review.fill("#auditOpinion", opinion)
        # 复核人签名与主审同一套扫码/复用接口（页面在 reviewer 模式也调 auditor/signQr）
        self._ensure_signature(review, role="auditor", button="#auditorScanSignBtn",
                               tip="#auditorSignTip")
        js_click(review.locator("#saveBtn"))
        msg = browser_helpers.wait_for_msg(self.page, self.frame, timeout_ms=30000)
        if "已提交主任审批" not in msg:
            raise AssertionError(f"复核提交未成功：{msg or '无提示信息'}")
        self.page.wait_for_timeout(1000)
        browser_helpers.close_all_layers(self.page)
        self.search(project_name)
        return self.status_of(project_name)

    # ── 签名（2026-12-08 起：审计员提交、主任审批都必填）──────────
    def _ensure_auditor_signature(self, review) -> None:
        """提交审理前完成审计员签名。"""
        self._ensure_signature(review, role="auditor", button="#auditorScanSignBtn",
                               tip="#auditorSignTip")

    def _ensure_director_signature(self, detail) -> None:
        """主任通过前完成主任签名（旧版页面没有签名入口，直接跳过）。"""
        self._ensure_signature(detail, role="director", button="#directorScanSignBtn",
                               tip="#directorSignTip")

    def _ensure_signature(self, frame, role: str, button: str, tip: str) -> None:
        """点【扫码签名】→ 复用常用签名 或 扫码页模拟手写 → 等提示变为“已签名”。

        线上给了两种方式；自动化优先复用本人常用签名，账户没有常用签名时，
        用第二个标签页打开 directorScanSign.html?token=… 模拟手写。token 取自页面自身的
        `{role}/signQr` 响应（只读监听，不直调业务接口），签完 PC 端轮询会自动收到。
        """
        sign_btn = frame.locator(button)
        if sign_btn.count() == 0:
            return  # 旧版没有签名要求
        if self._signature_ready(frame, tip):
            return

        tokens: list[str] = []
        needle = f"/{role}/signQr"

        def _capture(resp) -> None:
            if needle not in resp.url:
                return
            try:
                data = (resp.json() or {}).get("data") or {}
            except Exception:  # noqa: BLE001 - 非 JSON 响应忽略
                return
            token = str(data.get("token") or "")
            if token:
                tokens.append(token)

        self.page.on("response", _capture)
        try:
            js_click(sign_btn)
            deadline = time.time() + 20
            while time.time() < deadline:
                if self._try_reuse_signature(frame):
                    break
                if tokens:
                    self._sign_by_scan_page(tokens[0])
                    break
                self.page.wait_for_timeout(300)
            else:
                raise AssertionError(
                    f"{role} 签名弹窗未出现：既没有可复用的常用签名，也没拿到扫码 token")
        finally:
            self.page.remove_listener("response", _capture)

        if not self._wait_signature_ready(frame, tip, timeout_s=30):
            raise AssertionError(f"{role} 签名未生效（页面仍提示签名必填）")

    @staticmethod
    def _signature_ready(frame, tip: str) -> bool:
        node = frame.locator(tip)
        if node.count() == 0:
            return True
        text = node.inner_text() or ""
        return "已选用常用签名" in text or "签名已上传" in text

    def _wait_signature_ready(self, frame, tip: str, timeout_s: int = 30) -> bool:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self._signature_ready(frame, tip):
                return True
            self.page.wait_for_timeout(300)
        return False

    def _try_reuse_signature(self, frame=None) -> bool:
        """账户有常用签名时的弹层按钮是「复用签名 / 重新扫码 / 取消」，点复用即可。

        弹层在哪个文档不固定：审计员那层开在审理 iframe 内，主任那层是详情页自己的 layer，
        所以先查传入的 frame，再回退查顶层页面。
        """
        for holder in (frame, self.page):
            if holder is None:
                continue
            reuse = holder.locator(
                "a.layui-layer-btn0, a.layui-layer-btn1, a.layui-layer-btn2").filter(has_text="复用签名")
            if reuse.count() > 0:
                js_click(reuse.first)
                return True
        return False

    def _sign_by_scan_page(self, token: str) -> None:
        """在第二个标签页打开扫码签名页，用鼠标手写一笔后确认（等价于手机扫码）。"""
        base = getattr(getattr(self.session, "cfg", None), "base_url", "") or "http://127.0.0.1"
        scan_url = (base.rstrip("/")
                    + "/DisciplineInspection/view/purchaseAudit/directorScanSign.html?token=" + token)
        scan = self.page.context.new_page()
        try:
            scan.goto(scan_url, wait_until="domcontentloaded", timeout=30000)
            canvas = scan.locator("#canvas")
            canvas.wait_for(state="visible", timeout=20000)
            scan.locator("#signPanel").wait_for(state="visible", timeout=20000)
            box = canvas.bounding_box()
            if not box:
                raise AssertionError("扫码签名页的 canvas 没有尺寸")
            x = box["x"] + box["width"] * 0.25
            y = box["y"] + box["height"] * 0.5
            scan.mouse.move(x, y)
            scan.mouse.down()
            for step in range(1, 14):
                scan.mouse.move(x + step * 9, y + (14 if step % 2 else -14))
            scan.mouse.up()
            # 允许保存为常用签名时勾上，下次即可走“复用”快路径
            save_box = scan.locator("#saveSignature")
            if save_box.count() > 0 and save_box.is_visible():
                save_box.check(force=True)
            scan.locator("#ok").click()
            deadline = time.time() + 20
            while time.time() < deadline:
                text = scan.locator("#status").inner_text() or ""
                # 成功文案随服务端 msg 变化（“签名成功…” / “签名已提交，请回到电脑端继续办理”）
                if any(word in text for word in ("签名成功", "签名已提交", "请回到电脑端")):
                    return
                scan.wait_for_timeout(300)
            raise AssertionError(f"扫码签名页提交未成功：{(scan.locator('#status').inner_text() or '')[:120]}")
        finally:
            try:
                scan.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
                pass

    def pass_director(self, project_name: str, opinion: str = "自动化测试-审计通过") -> str:
        """主任办理通过：先填意见、完成签名，再点【通过】（旧 UI 走 prompt 填意见）。"""
        self.search(project_name)
        js_click(self._row_action(project_name, "handle"))
        detail = browser_helpers.get_frame(self.page, DETAIL_URL_PATTERN, timeout_ms=30000)
        detail.locator("#directorActionBar.is-visible").wait_for(state="visible", timeout=30000)
        self._fill_director_opinion(detail, opinion)
        self._ensure_director_signature(detail)
        js_click(detail.locator("#directorPassBtn"))
        msg = self._collect_director_result(opinion)
        if "请先完成签名" in msg:
            raise AssertionError(f"主任审批被签名拦下（自动化签名未生效）：{msg}")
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
