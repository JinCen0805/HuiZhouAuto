"""分包管理页（S05）：分包 → 新增子包 → 保存 → 确认锁定。"""
from __future__ import annotations

from core import browser as browser_helpers
from pages.common import READY_TIMEOUT_MS, click_row_event, wait_table_rows

MODULE_URL = "/HospitalProcurement/view/packageManagement/index.html"
MENU_ID = "0000006000002"
EDITOR_URL_PATTERN = "packageManagement/editor/index.html"


class PackageManagementPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        # 上次尝试失败时可能残留分包编辑弹窗（模态 iframe 会挡住列表【搜索】按钮）：
        # 重试/续跑前先清层，避免 S05 第二次尝试卡在 #packageSearchBtn 点击超时（M7Y-R01 实测）。
        browser_helpers.close_all_layers(self.page)
        self.frame = session.open_module(MODULE_URL, "分包管理", MENU_ID)
        wait_table_rows(self.frame)

    def search(self, request_name: str) -> None:
        self.frame.fill("[idname='requestName']", request_name)
        self.frame.click("#packageSearchBtn")
        self.frame.wait_for_timeout(1500)
        wait_table_rows(self.frame)

    def open_editor(self, request_code: str):
        """点击行“分包”，返回分包编辑 iframe。"""
        click_row_event(self.page, self.frame, request_code, "edit")
        return browser_helpers.get_frame(self.page, EDITOR_URL_PATTERN)

    def add_subpackage(self, editor_frame, subpackage_name: str) -> None:
        """新增子包。名称由调用方按“申请单名称-子包1/2/3”传入。"""
        add_button = editor_frame.locator("button[data-action='addPackage']").first
        add_button.wait_for(state="visible", timeout=15000)
        add_button.click()
        editor_frame.locator("#dialogPackageName").wait_for(state="visible", timeout=10000)
        editor_frame.fill("#dialogPackageName", subpackage_name)
        editor_frame.locator("#dialogPackageReason").fill("分包说明输入测试")
        # 勾选第一个未分配的预算计划
        checkboxes = editor_frame.locator(".package-item-select:not([disabled])")
        if checkboxes.count() == 0:
            raise LookupError("新增子包弹窗中没有可选择的预算计划")
        checkboxes.first.check(force=True)
        editor_frame.wait_for_timeout(300)
        # 2026-12-21：所选预算计划涉及政府采购（gov=是）时，弹窗会显示政采字段
        # （评标方式 / 投标有效期 / 货期·工期·服务期），其中货期必填；不全填保存会被拦
        # 「请填写货期」，子包不落库、45s 等不到子包名（M7Y-R01 选中 2027 政采计划 198 实测）。
        supply = editor_frame.locator("#dialogSupplyPeriod")
        if supply.count() > 0 and supply.is_visible():
            validity = editor_frame.locator("#dialogValidityOfBid")
            if validity.count() > 0 and not (validity.input_value() or "").strip():
                validity.fill("60")
            supply.fill("30日历天")
        editor_frame.locator(".layui-layer-btn a", has_text="保存").last.click()
        editor_frame.wait_for_timeout(2500)

    def subpackage_status(self, request_name: str) -> str:
        """读分包管理列表“是否分包”列文案（是/否）。"""
        cell = self.frame.locator(
            'td[data-field="requestName"] .layui-table-cell',
            has_text=request_name,
        ).first
        row = cell.locator("xpath=ancestor::tr")
        status_cell = row.locator('td[data-field="subpackageStatus"] .layui-table-cell')
        if status_cell.count() == 0:
            return ""
        return (status_cell.inner_text() or "").strip()

    def editor_contains(self, editor_frame, text: str) -> bool:
        try:
            editor_frame.locator("body", has_text=text).wait_for(timeout=5000)
            return True
        except Exception:  # noqa: BLE001
            return False

    def close_editor(self) -> None:
        button = self.page.locator(".layui-layer-btn a", has_text="关闭")
        if button.count() > 0:
            button.last.click()
        else:
            # 编辑页内的关闭按钮
            try:
                editor = browser_helpers.get_frame(self.page, EDITOR_URL_PATTERN, timeout_ms=3000)
                editor.locator("#closeBtn").click()
            except Exception:  # noqa: BLE001
                pass
        self.page.wait_for_timeout(1500)

    def confirm_in_editor(self, editor_frame, timeout_ms: int = 20000) -> str:
        """在编辑器底部点击“确认”锁定分包方案，并处理确认弹窗。

        2026-11-27 起分包列表行不再提供“确认”按钮（f0a6274f），确认入口只剩编辑器
        底部 #confirmBtn；该按钮在旧版前端同样存在，因此本地/线上通用。
        返回确认弹窗出现的位置（'top' / 'frame'），便于排查。
        """
        button = editor_frame.locator("#confirmBtn")
        button.wait_for(state="visible", timeout=READY_TIMEOUT_MS)
        try:
            editor_frame.locator("#confirmBtn:not(.visual-disabled)").first.wait_for(
                state="visible", timeout=timeout_ms)
        except Exception as exc:  # noqa: BLE001 - 超时后给出页面提示的原因
            reason = button.get_attribute("title") or "未知原因"
            raise LookupError(f"编辑器“确认”按钮不可用：{reason}") from exc
        button.click()
        where = browser_helpers.confirm_dialog(self.page, editor_frame)
        try:
            editor_frame.locator("#packageStatus", has_text="已确认分包").wait_for(
                timeout=timeout_ms)
        except Exception as exc:  # noqa: BLE001
            msg = browser_helpers.wait_for_msg(self.page, editor_frame, timeout_ms=1500)
            raise AssertionError(
                f"点击确认后编辑器未变为“已确认分包”：{msg or '无提示信息'}") from exc
        return where
