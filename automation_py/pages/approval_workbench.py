"""审批工作台「待办/已办」页：通用办理（BT14 / BT6 / BT13 等所有审批节点）。

布局要点（openresty c29222ac）：
- 三层 iframe：主框架 → iframe.mainIframe[name="采购工作台"]（procurementWorkbench/index.html#task-center?view=todo）
  → iframe.pwb-shell__frame[data-module-id="task-center"] → 待办列表 iframe（businessApproval/personal/todoTaskList.html）；
- 点行内【办理】（a[lay-event="toComplete"]）后，弹窗挂在 **top 文档**：
  div.layui-layer[hcui_pop_name="completedTab"] > iframe（businessApproval/personal/toCompletePage.html），
  底部【提交】.layui-layer-btn0 / 【返回】.layui-layer-btn1；提交前有 layer.confirm 二次确认；
- 弹窗内：审核结果 radio name=auditResult（Layui 重绘，点 + .layui-form-radio）、意见 #commentTextarea、
  BT6 采购办节点出现评标方式 select#bidEvaluationFormSelect（选“通过”后才显示）、
  BT13 选“采购办干事”的 select#handlerUserSelect（候选异步加载后会重绘）。BT13 选人位置随类别不同：
  紧急短链(<3万) 在「采购办主任审批」节点（有通过/驳回）；普通/紧急≥3万 在末节点
  「采购办主任指定采购办干事」（assign_only：没有通过/驳回，只有选人 + 提交）；
- BT13 待办行没有申请单号列，因此用“拦截待办列表响应 → 按 taskId 找 records 下标 = 行 data-index”定位。
- 弹层有 0.3s 缩放入场动画，动画期间按坐标点击会偏到相邻控件：open_dialog 返回前等 iframe 盒子稳定
  （wait_open_animation_done），_choose_pass 未选中时重新定位再点。
"""
from __future__ import annotations

import time

from core import browser as browser_helpers
from pages.common import READY_TIMEOUT_MS, confirm_or_msg, js_click

WORKBENCH_URL = ("/HospitalProcurement/view/procurementWorkbench/index.html"
                 "#task-center?view=todo")
TODO_URL_PATTERN = "businessApproval/personal/todoTaskList.html"
DIALOG_URL_PATTERN = "businessApproval/personal/toCompletePage.html"
DIALOG_SELECTOR = 'div.layui-layer[hcui_pop_name="completedTab"]'
TODO_LIST_API = "/EbiddingBusinessApproval/workflow/task/list/todo"


class ApprovalWorkbenchPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(WORKBENCH_URL, "采购工作台", "approval-workbench-todo")
        self.todo = browser_helpers.get_frame(self.page, TODO_URL_PATTERN, timeout_ms=READY_TIMEOUT_MS)
        self.todo.locator("#searchBtn").wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        self.dialog = None

    # ── 待办列表 ─────────────────────────────────────────────
    def reload_todo(self, timeout_ms: int = READY_TIMEOUT_MS) -> list[dict]:
        """点【搜索】并拦截列表响应，返回 records（下标即表格行 data-index）。"""
        with self.page.expect_response(lambda r: TODO_LIST_API in r.url, timeout=timeout_ms) as info:
            self.todo.locator("#searchBtn").click()
        body = info.value.json() or {}
        if not body.get("success"):
            raise RuntimeError(f"待办列表查询失败：{str(body)[:300]}")
        return (body.get("data") or {}).get("records") or []

    def row_index_of(self, task_id: str, timeout_s: int = 40) -> int:
        """在待办列表中找到指定 taskId 的行下标（列表按需刷新，最多等 timeout_s）。"""
        deadline = time.time() + timeout_s
        last = []
        while True:
            last = self.reload_todo()
            for i, row in enumerate(last):
                if str(row.get("id")) == str(task_id):
                    self.todo.locator(
                        f'.layui-table-main tbody tr[data-index="{i}"]'
                    ).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
                    return i
            if time.time() >= deadline:
                names = [f"{r.get('id')}:{r.get('name')}" for r in last[:10]]
                raise LookupError(f"待办列表未找到任务 {task_id}；当前：{names}")
            self.page.wait_for_timeout(1500)

    # ── 办理弹窗 ─────────────────────────────────────────────
    def open_dialog(self, index: int):
        # 原生 click：Layui 固定列在滚动/不溢出时会隐藏，普通 click 会反复等待可见性直至超时
        fixed = self.todo.locator(
            f'.layui-table-fixed-r tr[data-index="{index}"] a[lay-event="toComplete"]'
        )
        if fixed.count() > 0:
            js_click(fixed)
        else:
            js_click(self.todo.locator(
                f'.layui-table-main tbody tr[data-index="{index}"] a[lay-event="toComplete"]'
            ))
        self.page.locator(DIALOG_SELECTOR).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        dialog = browser_helpers.get_frame(self.page, DIALOG_URL_PATTERN)
        dialog.locator("#formTable").wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        self.wait_open_animation_done(dialog)
        return dialog

    @staticmethod
    def wait_open_animation_done(dialog, timeout_ms: int = 3000,
                                 interval_ms: int = 120) -> bool:
        """等 Layui 弹层入场动画结束：弹层 iframe 在顶层的盒子连续两次（间隔 interval_ms）一致。

        layer.open 默认 anim=0（layer-bounceIn，0.3s，scale 0.5→1）。动画期间 iframe 内元素的相对
        坐标不变，Playwright 的 stable 检查感知不到父文档的 scale，按坐标点击会随动画推进偏到相邻控件
        （2026-12-22 线上把「通过」点成了「退回上一节点」，勾选 5s 未生效；本地静态资源 no-cache
        让 iframe 加载稳定落在动画末尾，所以本地从未复现，线上 max-age 缓存命中时 iframe 在动画
        中段就可见）。拿不到盒子或超时都不阻断流程，返回 False 交给后续步骤按原逻辑处理。
        """
        try:
            element = dialog.frame_element()
        except Exception:  # noqa: BLE001 - frame 已销毁等情况交给后续步骤报错
            return False
        deadline = time.time() + timeout_ms / 1000
        last: tuple | None = None
        while time.time() < deadline:
            try:
                box = element.bounding_box()
            except Exception:  # noqa: BLE001 - 动画/布局切换瞬间读不到按未稳定处理
                box = None
            current = tuple(round(v) for v in box.values()) if box else None
            if current is not None and current == last:
                return True
            last = current
            dialog.page.wait_for_timeout(interval_ms)
        return False

    @staticmethod
    def _select_layui_option(frame, select_selector: str, value: str, timeout_ms: int = 15000) -> None:
        """Layui 重绘 select：点渲染节点展开后点 dd[lay-value]。候选异步加载时等待 option 出现。"""
        option = frame.locator(f"{select_selector} + .layui-form-select dl dd[lay-value='{value}']")
        option.first.wait_for(state="attached", timeout=timeout_ms)
        box = frame.locator(f"{select_selector} + .layui-form-select")
        box.locator(".layui-select-title").click()
        option.first.click()
        frame.wait_for_function(
            "([s, v]) => (document.querySelector(s) || {}).value === v",
            arg=[select_selector, value], timeout=5000,
        )

    def fill_dialog(self, dialog, comment: str, bid_evaluation_form: str = "",
                    handler_user_id: str = "") -> None:
        self._choose_pass(dialog)
        if comment:
            self._fill_comment(dialog, comment)
        if bid_evaluation_form:
            row = dialog.locator("tr.bid-evaluation-form-row")
            row.wait_for(state="visible", timeout=10000)
            self._select_layui_option(dialog, "#bidEvaluationFormSelect", bid_evaluation_form)
        self._fill_handler(dialog, handler_user_id=handler_user_id, required=True)

    @staticmethod
    def _choose_pass(dialog) -> None:
        """勾“通过”：原生 radio 被 Layui 隐藏，点渲染节点后校验已选中。

        点偏到相邻的「退回上一节点/驳回发起人」只是前端状态、未提交无副作用，再点「通过」即可
        切回；因此未选中时重新定位再点，最多 3 次（弹层入场动画期间的坐标竞态见
        wait_open_animation_done，这里是兜底）。
        """
        radio = 'input[name="auditResult"][value="1"]'
        choice = dialog.locator(f"{radio} + .layui-form-radio")
        choice.first.wait_for(state="visible", timeout=15000)
        checked = "(s) => { const el = document.querySelector(s); return !!el && el.checked; }"
        last_error: Exception | None = None
        for attempt in range(1, 4):
            choice.first.click()
            try:
                dialog.wait_for_function(checked, arg=radio, timeout=1500)
                return
            except Exception as exc:  # noqa: BLE001 - 未选中：重新定位再点
                last_error = exc
                if attempt < 3:
                    print(f"[审批] 勾选「通过」未生效，重试（第 {attempt} 次）")
        raise AssertionError(f"审批弹窗勾选「通过」3 次均未生效：{last_error}") from last_error

    @staticmethod
    def _fill_comment(dialog, comment: str) -> None:
        box = dialog.locator("#commentTextarea")
        if box.count() > 0:
            box.fill(comment)

    def _fill_handler(self, dialog, handler_keyword: str = "", handler_user_id: str = "",
                      required: bool = True, probe_ms: int = 5000) -> str:
        """选人：handler_keyword 按文案选、handler_user_id 按值选。

        required=False：本节点可能没有选人框（BT13 采购办主任审批只在紧急短链出现），
        没有就跳过；required=True：没有选人框直接报错（BT13 末节点必须指定干事）。
        """
        if not handler_keyword and not handler_user_id:
            return ""
        handler = dialog.locator("#handlerUserSelect")
        try:
            handler.wait_for(state="attached", timeout=15000 if required else probe_ms)
        except Exception:  # noqa: BLE001 - 非必选节点没有该控件属正常
            if required:
                raise AssertionError("本节点应选采购办干事，但弹窗里没有 #handlerUserSelect") from None
            print("[审批] 本节点无选人控件，跳过指定经办人")
            return ""
        if handler_keyword:
            return self._select_layui_option_by_text(dialog, "#handlerUserSelect", handler_keyword)
        self._select_layui_option(dialog, "#handlerUserSelect", handler_user_id)
        return handler_user_id

    def _wait_dialog_closed(self, timeout_s: int = 15) -> None:
        deadline = time.time() + timeout_s
        while time.time() < deadline and self.page.locator(DIALOG_SELECTOR).count() > 0:
            self.page.wait_for_timeout(200)

    def submit_dialog(self, dialog) -> str:
        """点弹窗底部【提交】→ 二次确认【确定】→ 等“办理成功”，并等弹窗关闭。

        部分节点（如“仅指定采购办干事”）提交后不弹二次确认、直接提示成功，两种都接受。
        """
        js_click(self.page.locator(f"{DIALOG_SELECTOR} .layui-layer-btn0"))
        kind, hint = confirm_or_msg(self.page, dialog, timeout_ms=15000)
        if kind == "msg":
            if "办理成功" in hint:
                self._wait_dialog_closed()
                return hint
            raise AssertionError(f"审批提交被前端校验拦下：{hint}")
        if kind != "confirm":
            raise AssertionError("审批提交后既未出现确认框也未出现提示")
        msg = browser_helpers.wait_for_msg(self.page, dialog, timeout_ms=8000)
        if "办理成功" not in msg:
            raise AssertionError(f"审批提交未成功：{msg or '无提示信息'}")
        self._wait_dialog_closed()
        return msg

    # ── 扫码签名（2026-12-10 起 BT6/BT8/BT13/BT14/BT25 必填）──────
    @staticmethod
    def _signature_ready(dialog) -> bool:
        tip = dialog.locator("#approvalSignTip")
        if tip.count() == 0:
            return True
        text = (tip.inner_text() or "").strip()
        return "已选用常用签名" in text or "签名已上传" in text

    @staticmethod
    def _try_reuse_signature(dialog) -> bool:
        """账户已保存常用签名时的弹层按钮是「复用签名 / 重新扫码 / 取消」，点复用即可。

        弹层由 approvalScanSign.js 用该 iframe 自己的 layer.open 打开，先查弹窗 iframe，
        再冒泡查顶层页面（防御两种宿主实现）。
        """
        for holder in (dialog, dialog.page):
            try:
                reuse = holder.locator(".layui-layer-btn a").filter(has_text="复用签名")
                if reuse.count() > 0 and reuse.first.is_visible():
                    js_click(reuse.first)
                    return True
            except Exception:  # noqa: BLE001 - 弹层已关闭等，交给轮询
                continue
        return False

    def _sign_by_scan_page(self, scan_url: str, dialog) -> None:
        """在新标签页打开扫码签名页，用鼠标手写一笔后确认（等价于手机扫码）。"""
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
            # 首次签名顺便存成常用签名，后续审批直接走“复用签名”快路径
            save_box = scan.locator("#saveSignature")
            if save_box.count() > 0 and save_box.is_visible():
                save_box.check(force=True)
            scan.locator("#ok").click()
            deadline = time.time() + 25
            while time.time() < deadline:
                text = scan.locator("#status").inner_text() or ""
                if any(word in text for word in ("签名成功", "已保存为您的常用签名")):
                    return
                scan.wait_for_timeout(300)
            raise AssertionError(
                f"扫码签名页提交未成功：{(scan.locator('#status').inner_text() or '')[:120]}")
        finally:
            try:
                scan.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
                pass

    def ensure_signature(self, dialog, timeout_s: int = 90) -> bool:
        """确保办理弹窗已带签名；返回是否执行了签名动作。

        非签名流程（弹窗没有 `#approvalSignRow`）直接返回 False。有常用签名 → 复用；
        没有 → 读二维码图片解码出扫码页 URL，开新标签页手写签名，PC 端 3s 轮询自动回填。
        二维码 120s 过期会自动刷新，扫码页失败时重新取一次二维码再试（最多 2 轮）。
        """
        if dialog.locator("#approvalSignRow").count() == 0:
            return False
        # 弹窗打开时 mount 会异步查一次签名状态（重试场景任务可能已签过），先等它落定
        settle = time.time() + 6
        while time.time() < settle and not self._signature_ready(dialog):
            dialog.wait_for_timeout(300)
        if self._signature_ready(dialog):
            return False

        js_click(dialog.locator("#approvalScanSignBtn"))
        deadline = time.time() + timeout_s
        attempts = 0
        while time.time() < deadline:
            if self._signature_ready(dialog):
                print("[审批] 签名已生效")
                return True
            if self._try_reuse_signature(dialog):
                dialog.wait_for_timeout(800)
                continue
            qr = dialog.locator("#approvalSignQrImage")
            if qr.count() > 0 and attempts < 2:
                data_url = qr.get_attribute("src") or ""
                if data_url.startswith("data:image"):
                    from core.qr import decode_qr_data_url

                    scan_url = decode_qr_data_url(data_url)
                    print(f"[审批] 解码签名二维码 → {scan_url[:90]}…")
                    attempts += 1
                    try:
                        self._sign_by_scan_page(scan_url, dialog)
                    except Exception as exc:  # noqa: BLE001 - 换新二维码再试
                        print(f"[审批] 扫码页签名失败（第 {attempts} 次）：{str(exc)[:150]}")
                        self._close_qr_layer(dialog)
                        dialog.wait_for_timeout(500)
                        js_click(dialog.locator("#approvalScanSignBtn"))
                        continue
                    # 扫码页已确认，等 PC 端轮询回填（最多 25s）
                    wait_signed = time.time() + 25
                    while time.time() < wait_signed:
                        if self._signature_ready(dialog):
                            print("[审批] 签名已生效（扫码页手写）")
                            return True
                        dialog.wait_for_timeout(500)
                    self._close_qr_layer(dialog)
                    dialog.wait_for_timeout(500)
                    js_click(dialog.locator("#approvalScanSignBtn"))
            dialog.wait_for_timeout(500)
        tip = ""
        node = dialog.locator("#approvalSignTip")
        if node.count() > 0:
            tip = (node.inner_text() or "").strip()
        raise AssertionError(f"审批签名未生效（弹窗仍提示签名必填）：{tip or '无提示'}")

    @staticmethod
    def _close_qr_layer(dialog) -> None:
        """关掉「手机扫码签名」弹层，便于重新生成二维码。"""
        for holder in (dialog, dialog.page):
            try:
                close = holder.locator(".layui-layer-page .layui-layer-setwin a, "
                                       ".layui-layer .layui-layer-close")
                if close.count() > 0 and close.first.is_visible():
                    js_click(close.first)
                    return
            except Exception:  # noqa: BLE001 - 弹层已关等情况
                continue

    def complete(self, task_id: str, comment: str, bid_evaluation_form: str = "",
                 handler_user_id: str = "") -> str:
        """办理一条待办（按 taskId）：定位行 → 办理 → 通过（按需选评标方式/经办人）→ 签名 → 提交。"""
        index = self.row_index_of(task_id)
        dialog = self.open_dialog(index)
        self.fill_dialog(dialog, comment, bid_evaluation_form=bid_evaluation_form,
                         handler_user_id=handler_user_id)
        self.ensure_signature(dialog)
        msg = self.submit_dialog(dialog)
        browser_helpers.close_all_layers(self.page)
        return msg

    # ── 纯 UI 定位：按行内容找待办（不需要 taskId）────────────
    def todo_rows(self) -> list[dict]:
        """读待办列表当前页行（申请编号/名称/流程名称/任务名称/子包编号/data-index）。"""
        return self.todo.evaluate(
            """() => Array.from(document.querySelectorAll('.layui-table-main tbody tr[data-index]'))
                .map(tr => {
                    const get = (f) => {
                        const td = tr.querySelector(`td[data-field="${f}"]`);
                        return td ? (td.innerText || '').trim() : '';
                    };
                    return {index: tr.getAttribute('data-index'),
                            requestCode: get('purchaseRequestCode'),
                            requestName: get('purchaseRequestName'),
                            processName: get('processDefinitionName'),
                            taskName: get('name'),
                            sectionCode: get('purchaseSectionCode'),
                            title: get('piName'),
                            text: (tr.innerText || '').trim()};
                }).filter(r => r.processName || r.taskName)"""
        )

    @staticmethod
    def match_todo_row(rows: list[dict], request_code: str = "", process_name: str = "",
                       task_name: str = "", request_codes: tuple[str, ...] = ()) -> dict | None:
        """在待办行里找目标行：单号匹配 + 流程名称包含 + 任务名称匹配。

        request_code / request_codes：任一命中即可（BT13 行的编号可能退化为执行项目号 EP-…）。
        给了单号就必须命中，绝不退化成“只按任务名”跨单匹配——否则续跑时会把别人单据的同名待办
        当成自己的，提交阶段再按本单号找不到而失败。
        任务名优先“完全相同”，没有才退化为“包含”，避免「分管院领导审批」先命中
        「承办部门分管院领导审批」、「采购办主任」命中「采购办主任指定采购办干事」。
        """
        codes = tuple(c for c in (request_code, *request_codes) if c)

        def matches(row: dict, exact_task: bool) -> bool:
            if codes:
                actual_code = row.get("requestCode") or ""
                if not any(code in actual_code for code in codes):
                    return False
            if process_name and process_name not in (row.get("processName") or ""):
                return False
            if task_name:
                actual = row.get("taskName") or ""
                if exact_task and actual != task_name:
                    return False
                if not exact_task and task_name not in actual:
                    return False
            return True

        for exact in (True, False):
            for row in rows:
                if matches(row, exact):
                    return row
        return None

    def find_todo_index(self, request_code: str = "", process_name: str = "",
                        task_name: str = "", timeout_s: int = 60,
                        request_codes: tuple[str, ...] = ()) -> int:
        """按行内容找待办行（不靠接口 taskId）：单号匹配 + 流程/任务名称匹配。"""
        deadline = time.time() + timeout_s
        last: list[dict] = []
        while True:
            self.todo.locator("#searchBtn").click()
            self.page.wait_for_timeout(1200)
            for turn in range(3):
                last = self.todo_rows()
                hit = self.match_todo_row(last, request_code=request_code,
                                          process_name=process_name, task_name=task_name,
                                          request_codes=request_codes)
                if hit is not None:
                    index = int(hit["index"])
                    self.todo.locator(
                        f'.layui-table-main tbody tr[data-index="{index}"]'
                    ).wait_for(state="visible", timeout=READY_TIMEOUT_MS)
                    return index
                next_btn = self.todo.locator(".layui-laypage-next").first
                if next_btn.count() == 0 or "layui-disabled" in (next_btn.get_attribute("class") or ""):
                    break
                next_btn.click()
                self.page.wait_for_timeout(1200)
            if time.time() >= deadline:
                names = [f"{r.get('processName')}/{r.get('taskName')}"
                         f"({r.get('requestCode') or '—'})" for r in last[:10]]
                raise LookupError(
                    f"待办列表未找到匹配行（单号={request_code or request_codes!r} 流程={process_name!r} "
                    f"任务={task_name!r}）；当前：{names}")
            self.page.wait_for_timeout(1500)

    @staticmethod
    def pick_option_index(texts: list[str], keyword: str) -> int:
        """按关键字选下拉项：优先“关键字后面不是数字”的选项，避免选中「采购办经办人1」。

        返回下标；没有匹配返回 -1。同组内取文本最短者（更接近纯姓名/岗位名）。
        """
        if not keyword:
            return 0 if texts else -1
        import re

        exactish = [i for i, t in enumerate(texts)
                    if re.search(re.escape(keyword) + r"(?!\d)", t or "")]
        loose = [i for i, t in enumerate(texts) if keyword in (t or "")]
        candidates = exactish or loose
        if not candidates:
            return -1
        return min(candidates, key=lambda i: (len(texts[i] or ""), i))

    @classmethod
    def _select_layui_option_by_text(cls, frame, select_selector: str, keyword: str,
                                     timeout_ms: int = 15000) -> str:
        """Layui 重绘 select：按选项文本选人（如“采购办经办人”）；返回实际选中文本。"""
        box = frame.locator(f"{select_selector} + .layui-form-select")
        deadline = time.time() + timeout_ms / 1000
        while time.time() < deadline:
            box.locator(".layui-select-title").click()
            dd = box.locator("dl dd[lay-value]")
            if dd.count() > 0:
                texts = [(dd.nth(i).inner_text() or "").strip() for i in range(dd.count())]
                index = cls.pick_option_index(texts, keyword)
                if index >= 0:
                    dd.nth(index).click()
                    print(f"[审批] 选择下拉项：{texts[index]}")
                    return texts[index]
            frame.wait_for_timeout(500)
        raise LookupError(f"审批弹窗下拉里没有含 {keyword!r} 的选项")

    def complete_ui(self, request_code: str = "", process_name: str = "", task_name: str = "",
                    comment: str = "", bid_evaluation_form: str = "",
                    handler_keyword: str = "", handler_user_id: str = "",
                    assign_only: bool = False, handler_required: bool = True,
                    request_codes: tuple[str, ...] = ()) -> str:
        """办理一条待办（纯 UI 定位）：按行内容找行 → 办理 → 通过 → 提交。

        assign_only：只指定人员、没有通过/驳回单选（BT13 末节点“采购办主任指定采购办干事”）；
        handler_required：本节点是否必须选人，False 时“有选人框就选、没有就跳过”；
        request_codes：额外可接受的单号（如 BT13 行显示的 EP 执行项目号）。
        """
        try:
            index = self.find_todo_index(request_code=request_code, process_name=process_name,
                                         task_name=task_name, request_codes=request_codes)
            dialog = self.open_dialog(index)
            if not assign_only:
                self._choose_pass(dialog)
            if comment:
                self._fill_comment(dialog, comment)
            if bid_evaluation_form:
                row = dialog.locator("tr.bid-evaluation-form-row")
                row.wait_for(state="visible", timeout=10000)
                self._select_layui_option(dialog, "#bidEvaluationFormSelect", bid_evaluation_form)
            self._fill_handler(dialog, handler_keyword=handler_keyword,
                               handler_user_id=handler_user_id, required=handler_required)
            self.ensure_signature(dialog)
            return self.submit_dialog(dialog)
        finally:
            # 失败也必须收弹层：遗留的 layui-layer-shade 会挡住下一次 #searchBtn 点击
            browser_helpers.close_all_layers(self.page)
