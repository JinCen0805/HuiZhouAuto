"""采购申请管理页（S01）：发起采购申请 → 保存草稿 → 确认。"""
from __future__ import annotations

import re
import time
from datetime import date

from core import browser as browser_helpers
from pages.common import (
    click_row_event,
    find_row_by_text,
    js_click,
    wait_table_rows,
    wait_table_settled,
)

MODULE_URL = "/HospitalProcurement/view/procurementApply/list.html"
MENU_ID = "0000006000001"


class ProcurementApplyPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        self.last_error_text = ""  # 最近一次保存草稿被拒的原因（供调用方重试判断）
        self.frame = session.open_module(MODULE_URL, "采购申请管理", MENU_ID)
        browser_helpers.close_all_layers(self.page)
        self._close_stale_edit_layer()
        # 页签可能停在上次的位置（发起/申请单管理），只等页签就绪；调用方按需切换
        self.frame.locator(".layui-tab-title li[lay-id='launch']").first.wait_for(
            state="attached", timeout=20000
        )

    # ── 发起采购申请 ─────────────────────────────────────────
    def _selectable_buttons(self):
        return self.frame.locator(
            "button[lay-event='singleLaunch']:not(.operation-disabled):visible"
        )

    def selectable_plan_count(self) -> int:
        return self._selectable_buttons().count()

    def selectable_plan_entries(self) -> list[dict]:
        """返回当前可发起计划列表（索引 + 行文本 + uuid + 后端是否放行）。

        eligible 来自同一张表的缓存数据（已生效/审批通过/未引用/未过期），单条发起时优先选它，
        避免“打开编辑弹窗→保存被后端拒→换下一个”的无谓循环。
        """
        rows_info = [row for group in self.selectable_plan_groups() for row in group]
        eligibility = {str(row.get("uuid") or ""): bool(row.get("eligible"))
                       for row in rows_info}
        gov_by_uuid = {str(row.get("uuid") or ""): str(row.get("gov") or "")
                       for row in rows_info}
        entries = []
        buttons = self._selectable_buttons()
        for index in range(buttons.count()):
            try:
                row = buttons.nth(index).locator("xpath=ancestor::tr")
                text = row.inner_text(timeout=3000).strip()
                uuid = row.locator("input.launch-reserve-checkbox").first.get_attribute(
                    "data-uuid") or ""
            except Exception:  # noqa: BLE001
                text, uuid = "", ""
            entries.append({"index": index, "text": text, "uuid": uuid,
                            "eligible": eligibility.get(uuid, True),
                            "gov": gov_by_uuid.get(uuid, "")})
        return entries

    def selectable_plan_text(self, index: int = 0) -> str:
        buttons = self._selectable_buttons()
        if buttons.count() == 0:
            body = self.frame.locator("body").inner_text(timeout=5000)
            raise LookupError(f"没有可发起的预算计划（非本部门/已引用？）：{body[:300]!r}")
        row = buttons.nth(index).locator("xpath=ancestor::tr")
        return row.inner_text().strip()

    def first_selectable_plan_text(self) -> str:
        return self.selectable_plan_text(0)

    def click_single_launch(self, index: int = 0):
        """点击第 index 条可发起的“单独发起”，返回新增采购申请的 layer iframe。"""
        button = self._selectable_buttons().nth(index)
        button.scroll_into_view_if_needed(timeout=5000)
        button.click(force=True, timeout=10000)
        return browser_helpers.get_frame(self.page, "procurementApply/edit.html")

    # ── 组合发起（一条申请单使用多个预算计划）─────────────────
    def search_plans(self, keyword: str) -> None:
        """按预算计划名称过滤，便于只组合指定来源的计划。"""
        field = self.frame.locator("[idName='projectName']")
        field.fill(keyword)
        self.frame.click("#launchSearchBtn")
        self.frame.wait_for_timeout(1500)
        wait_table_rows(self.frame)

    def next_page(self) -> bool:
        """翻到下一页预算计划；没有下一页返回 False。"""
        button = self.frame.locator(".layui-laypage-next").first
        if button.count() == 0:
            return False
        classes = button.get_attribute("class") or ""
        if "layui-disabled" in classes:
            return False
        button.click()
        self.frame.wait_for_timeout(1500)
        wait_table_rows(self.frame)
        return True

    def selectable_plan_groups(self) -> list[list[dict]]:
        """按“项目类型 + 是否政府采购 + 是否预留中小企业份额”分组可勾选的预算计划。

        每行附带后端判定要用的字段（来自页面自己的表格数据，不额外调接口）：
        `status / quoted / approval_status / valid_from / valid_end / not_started / expired / child_count / eligible`。
        页面只看“是否过期”，不看“是否已生效/审批是否通过”，这两种计划照样能勾选，
        但后端 `quoteLocked` 会拒（2026-12-08 线上实测 GP2026-086~090 未生效、`7b4be212` 审批未通过）。
        2026-12-20 起预算计划支持二级子计划：有子计划的父计划后端会拒
        （「该计划已包含子计划，不能直接引用」），`childCount > 0` 的行同样不构成 eligible。
        """
        rows = self.frame.evaluate(
            """() => {
                const cache = ((window.layui && window.layui.table && window.layui.table.cache)
                    || {})['reserveLaunchTable'] || [];
                const src = (Array.isArray(window.selectableReserveRows)
                    && window.selectableReserveRows.length) ? window.selectableReserveRows : cache;
                const byUuid = {};
                (src || []).forEach(row => { if (row && row.uuid) byUuid[String(row.uuid)] = row; });
                const out = [];
                document.querySelectorAll('.layui-table-view').forEach(view => {
                    if (view.offsetParent === null) return;
                    view.querySelectorAll('.layui-table-main tbody tr[data-index]').forEach(tr => {
                        const cb = tr.querySelector('input.launch-reserve-checkbox');
                        if (!cb || cb.disabled) return;
                        const uuid = cb.getAttribute('data-uuid') || '';
                        if (!uuid) return;
                        const raw = byUuid[uuid] || {};
                        const cell = (f) => {
                            const td = tr.querySelector('td[data-field="' + f + '"]');
                            return td ? (td.innerText || '').trim() : '';
                        };
                        out.push({
                            uuid: uuid,
                            type: cb.getAttribute('data-type') || '',
                            gov: cb.getAttribute('data-gov') || '',
                            sme: cb.getAttribute('data-sme') || '',
                            status: String(raw.status == null ? '' : raw.status),
                            quoted: raw.isQuoted,
                            approval_status: String(raw.approvalStatus == null ? '' : raw.approvalStatus),
                            valid_start: String(raw.validityStartDate == null ? '' : raw.validityStartDate),
                            valid_end: String(raw.validityEndDate == null ? '' : raw.validityEndDate),
                            child_count: Number(raw.childCount == null ? (raw.child_count == null ? 0 : raw.child_count) : raw.childCount),
                            validity: cell('validity'),
                            text: (tr.innerText || '').replace(/\\s+/g, ' ').trim()
                        });
                    });
                });
                return out;
            }"""
        )
        today = date.today().isoformat()
        for row in rows:
            start = str(row.get("valid_start") or "")[:10]
            end = str(row.get("valid_end") or "")[:10]
            if not start:
                match = re.search(r"(\d{4}-\d{2}-\d{2})", row.get("validity") or "")
                start = match.group(1) if match else ""
            if not end:
                dates = re.findall(r"(\d{4}-\d{2}-\d{2})", row.get("validity") or "")
                end = dates[1] if len(dates) > 1 else ""
            quoted = row.get("quoted")
            quoted = quoted is True or str(quoted).lower() in ("true", "1")
            status = row.get("status") or ""
            approval = row.get("approval_status") or ""
            row["valid_from"] = start
            row["not_started"] = bool(start) and start > today
            row["expired"] = bool(end) and end < today
            try:
                child_count = int(row.get("child_count") or 0)
            except (TypeError, ValueError):
                child_count = 0
            row["child_count"] = child_count
            row["eligible"] = (
                (not status or status in ("未执行", "储备中"))
                and not quoted
                and (not approval or approval == "APPROVED")
                and not row["not_started"] and not row["expired"]
                and not child_count
                # 2026-12-21：选中「政府采购=是」的预算计划，分包确认后调研会由
                # HospitalPurchaseGovSurveyHandoffService 移交给政采平台（政采市场调研管理），
                # 院内「调研项目管理」查无此单 → S06 起会断链；v2 主链只走非政采计划，故不选。
                and str(row.get("gov") or "") != "是"
            )
        groups: dict[tuple, list[dict]] = {}
        for row in rows:
            groups.setdefault((row["type"], row["gov"], row["sme"]), []).append(row)
        return list(groups.values())

    def compatible_plan_group(self, count: int, exclude: set[str] | None = None,
                              usable_only: bool = True) -> list[dict]:
        """取第一组数量足够的可组合预算计划。

        exclude：要跳过的 uuid（后端报「储备项目不可引用或已被占用」的计划）。
        usable_only：优先只用后端会放行的计划（已生效 + 审批通过 + 未引用 + 未过期）；
        没有这种组时退回全量，由保存失败后的排除重试兜底。
        """
        blocked = exclude or set()
        groups = self.selectable_plan_groups()

        def pick(require_usable: bool) -> list[dict] | None:
            for group in groups:
                usable = [row for row in group
                          if str(row.get("uuid") or "") not in blocked
                          and (not require_usable or row.get("eligible"))]
                if len(usable) >= count:
                    return usable[:count]
            return None

        found = pick(True) if usable_only else None
        if found is None:
            found = pick(False)
            if found:
                pending = [row for row in found if not row.get("eligible")]
                if pending:
                    print(f"[S01] 注意：{len(pending)} 个候选计划后端可能拒绝（未生效/审批未通过/已引用）："
                          f"{[p.get('text', '')[:14] for p in pending]}")
        if found is not None:
            return found
        sizes = [len(group) for group in groups]
        raise LookupError(f"没有 {count} 个可组合的预算计划（同项目类型/政采/中小企业口径）；分组大小={sizes}")

    def clear_plan_selection(self) -> None:
        """清空已勾选的预算计划（优先用页面自带的 clearLaunchSelection，跨页勾选也能清掉）。"""
        try:
            used = self.frame.evaluate(
                """() => {
                    if (typeof window.clearLaunchSelection === 'function') {
                        window.clearLaunchSelection();
                        return 'page-fn';
                    }
                    document.querySelectorAll('.launch-reserve-checkbox').forEach(el => {
                        if (el.checked) {
                            el.checked = false;
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    });
                    return 'dom';
                }"""
            )
            self.frame.wait_for_timeout(300)
            if used != "page-fn":
                print("[S01] 页面没有 clearLaunchSelection，已按 DOM 取消勾选")
        except Exception:  # noqa: BLE001 - 清理失败不影响后续勾选
            pass

    def launch_page_no(self) -> int:
        """当前页码（读“可见”表格的 laypage 激活项，便于日志/排查）。"""
        try:
            text = self.frame.evaluate(
                """() => {
                    const view = Array.from(document.querySelectorAll('.layui-table-view'))
                        .find(v => v.offsetParent !== null);
                    const em = view && view.querySelector('.layui-laypage-em');
                    return em ? (em.innerText || '').trim() : '';
                }"""
            )
            return int(text or 1)
        except Exception:  # noqa: BLE001
            return 1

    def combine_launch(self, plans: list[dict]):
        """勾选多个预算计划并点“组合发起申请”，返回新增采购申请的 layer iframe。"""
        self.clear_plan_selection()  # 上一次失败可能残留勾选，会把已排除的计划又带上
        for plan in plans:
            checkbox = self.frame.locator(
                f".launch-reserve-checkbox[data-uuid='{plan['uuid']}']:visible"
            ).first
            checkbox.check(force=True)
            self.frame.wait_for_timeout(300)
        button = self.frame.locator("#combineLaunchBtn")
        button.wait_for(state="visible", timeout=10000)
        for _ in range(30):
            if button.is_enabled():
                break
            self.frame.wait_for_timeout(300)
        button.click()
        return browser_helpers.get_frame(self.page, "procurementApply/edit.html")

    def fill_draft(self, edit_frame, data: dict) -> None:
        edit_frame.locator("[idname='projectName']").wait_for(state="visible", timeout=15000)
        edit_frame.fill("[idname='projectName']", data["project_name"])
        # Layui 会把原生 select 隐藏，直接 set value + 触发 change（与页面 getParamByIdName 一致）
        edit_frame.evaluate(
            """(value) => {
                const el = document.querySelector("[idname='projectAttribute']");
                if (!el) throw new Error('projectAttribute 不存在');
                el.value = value;
                el.dispatchEvent(new Event('change', { bubbles: true }));
                if (window.form && typeof window.form.render === 'function') {
                    window.form.render('select');
                }
            }""",
            data.get("project_attribute", "1"),
        )
        edit_frame.fill("[idname='purchaseContent']", data["purchase_content"])
        edit_frame.fill("[idname='applicationReason']", data["application_reason"])
        edit_frame.wait_for_timeout(300)

    def _edit_layer_open(self) -> bool:
        return any("procurementApply/edit.html" in f.url for f in self.page.frames)

    def _close_stale_edit_layer(self) -> None:
        """关闭可能残留/自动恢复的采购申请编辑弹窗（不影响新建流程）。"""
        if not self._edit_layer_open():
            return
        close_btn = self.page.locator(
            ".layui-layer:has(iframe[src*='procurementApply/edit.html']) .layui-layer-close"
        ).last
        if close_btn.count() > 0:
            try:
                close_btn.click(timeout=3000)
                self.page.wait_for_timeout(800)
            except Exception:  # noqa: BLE001 - 关闭失败则交给后续逻辑
                pass

    def _error_layer_text(self) -> str:
        """返回保存失败类提示弹窗文本（没有则空串）。"""
        layers = self.page.locator(".layui-layer")
        for i in range(layers.count()):
            try:
                text = (layers.nth(i).inner_text(timeout=1000) or "").strip()
            except Exception:  # noqa: BLE001
                continue
            if any(word in text for word in
                   ("不存在", "不可引用", "失败", "错误", "不能", "请选择", "请输入")):
                return text
        return ""

    def save_draft(self) -> bool:
        """点击“保存草稿”；成功返回 True，失败（弹窗提示/选中不合法）返回 False。

        失败原因写到 self.last_error_text，调用方据此决定是否换一组预算计划重试。
        """
        self.last_error_text = ""
        save_button = self.page.locator(".layui-layer-btn a", has_text="保存草稿").last
        save_button.wait_for(state="visible", timeout=10000)
        save_button.click()
        for _ in range(40):  # 最多 20s
            if not self._edit_layer_open():
                return True
            error_text = self._error_layer_text()
            if error_text:
                print(f"[S01] 保存草稿被拒绝：{error_text[:120]!r}")
                self.last_error_text = error_text
                self._close_all_layers()
                return False
            self.page.wait_for_timeout(500)
        body = ""
        for frame in self.page.frames:
            if "procurementApply/edit.html" in frame.url:
                try:
                    body = frame.locator("body").inner_text(timeout=3000)[:500]
                except Exception:  # noqa: BLE001
                    pass
        print(f"[S01] 保存草稿超时未关闭；弹窗文本：{body!r}")
        self._close_all_layers()
        return False

    def _close_all_layers(self) -> None:
        try:
            self.page.evaluate(
                """() => {
                    try { if (window.top && window.top.layer) window.top.layer.closeAll(); } catch (e) {}
                    try { if (window.layer) window.layer.closeAll(); } catch (e) {}
                }"""
            )
            self.page.wait_for_timeout(800)
        except Exception:  # noqa: BLE001
            pass
        self._close_stale_edit_layer()

    # ── 申请单管理 / 确认 ───────────────────────────────────
    def open_applications_tab(self) -> None:
        tab = self.frame.locator(".layui-tab-title li[lay-id='applications']").first
        tab.wait_for(state="attached", timeout=10000)
        if "layui-this" not in (tab.get_attribute("class") or ""):
            js_click(tab)  # 原生 click：页签容器被外层隐藏时也能切换
        self.frame.locator("#applicationTable + .layui-table-view").first.wait_for(
            state="visible", timeout=15000)
        # 允许空表：上一次搜索无结果时列表会停在「暂无数据」，按单号再搜不应被判超时
        wait_table_settled(self.frame, allow_empty=True)

    def open_launch_tab(self) -> None:
        """切回“发起采购申请”页签（默认）。"""
        tab = self.frame.locator(".layui-tab-title li[lay-id='launch']").first
        tab.wait_for(state="attached", timeout=10000)
        if "layui-this" in (tab.get_attribute("class") or ""):
            return
        js_click(tab)
        self.frame.wait_for_timeout(800)

    def search_applications(self, name: str = "", code: str = "") -> None:
        """在“申请单管理”页签按名称/申请编号搜索（同名去重、状态读取、续跑定位）。"""
        self.open_applications_tab()
        name_field = self.frame.locator("#applicationSearchBar input[idName='requestName']")
        code_field = self.frame.locator("#applicationSearchBar input[idName='requestCode']")
        name_field.wait_for(state="visible", timeout=10000)
        name_field.fill(name or "")
        if code_field.count() > 0:
            code_field.fill(code or "")
        self.frame.click("#applicationSearchBtn")
        self.frame.wait_for_timeout(1200)

    def application_rows(self) -> list[dict]:
        """读申请单管理当前页行（申请编号/名称/状态）。"""
        return self.frame.evaluate(
            """() => Array.from(document.querySelectorAll(
                    '#applicationTable + .layui-table-view .layui-table-main tbody tr[data-index]'))
                .map(tr => {
                    const get = (f) => {
                        const td = tr.querySelector(`td[data-field="${f}"]`);
                        return td ? (td.innerText || '').trim() : '';
                    };
                    return {requestCode: get('requestCode'), requestName: get('requestName'),
                            status: get('status'), text: (tr.innerText || '').trim()};
                }).filter(r => r.requestName)"""
        )

    def has_application(self, name: str) -> bool:
        return any(row.get("requestName") == name for row in self.application_rows())

    def application_status(self, name: str) -> str:
        for row in self.application_rows():
            if row.get("requestName") == name:
                return row.get("status") or ""
        body = self.frame.locator("body").inner_text(timeout=5000)
        raise LookupError(f"申请单管理未找到 {name!r}；页面文本：{body[:300]!r}")

    def find_application_row(self, project_name: str):
        return find_row_by_text(self.frame, project_name)

    def request_code_of(self, project_name: str) -> str:
        import re

        text = self.find_application_row(project_name).inner_text()
        match = re.search(r"[A-Z]{2,}-[A-Z0-9]+-CG\d+", text)
        if not match:
            raise LookupError(f"未能从行文本解析申请编号：{text[:200]!r}")
        return match.group()

    def confirm_application(self, project_name: str) -> str:
        """点击列表行“确认”，处理确认弹窗，返回操作方式（top/frame）。"""
        click_row_event(self.page, self.frame, project_name, "confirm")
        return browser_helpers.confirm_dialog(self.page, self.frame)
