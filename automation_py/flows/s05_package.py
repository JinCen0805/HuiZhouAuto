"""S05 项目分包：新增子包 → 保存 → 确认锁定 → 断言待调研 + 调研项目生成。"""
from __future__ import annotations

from api.hp_api import get_purchase_request
from core.assert_helper import assert_status
from flows.common import wait_until
from pages.package_management import PackageManagementPage

SURVEY_MODULE_URL = (
    "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyProject/list.html"
)


def s05_package(session, ctx: dict) -> dict:
    """执行分包，断言 status=7 待调研、subpackageStatus=1，并验证调研项目生成。"""
    page = PackageManagementPage(session)
    page.search(ctx["project_name"])

    editor = page.open_editor(ctx["request_code"])
    plan_count = int(ctx.get("plan_count") or 1)
    for index in range(1, plan_count + 1):
        subpackage_name = f"{ctx['project_name']}-子包{index}"
        page.add_subpackage(editor, subpackage_name)
        # 本机同时跑 20+ 服务（含 OnlyOffice）时编辑页重渲染会变慢，等待放宽到 45s
        try:
            wait_until(
                lambda name=subpackage_name: page.editor_contains(editor, name),
                timeout_s=45,
                message=f"新增子包后编辑页未出现子包名 {subpackage_name!r}",
            )
        except TimeoutError:
            # 编辑页可能已重载（frame 换代），按 URL 重新取一次再判定
            from core import browser as browser_helpers

            fresh = browser_helpers.get_frame(session.page,
                                              "packageManagement/editor/index.html",
                                              timeout_ms=15000)
            editor = fresh
            wait_until(
                lambda name=subpackage_name: page.editor_contains(editor, name),
                timeout_s=45,
                message=f"新增子包后编辑页未出现子包名 {subpackage_name!r}（已重取 frame）",
            )
        print(f"[S05] 子包已保存：{subpackage_name}")
    # 2026-11-27 起列表行无“确认”按钮，改为在编辑器底部确认锁定后再关闭
    where = page.confirm_in_editor(editor)
    print(f"[S05] 分包方案已确认锁定（弹窗：{where}）")
    page.close_editor()

    record = wait_until(
        lambda: (lambda r: r if r and str(r.get("status")) == "7"
                 and int(r.get("subpackageStatus") or 0) == 1 else None)(
            get_purchase_request(session, ctx["request_code"], ctx["department_id"])
        ),
        timeout_s=25,
        message="分包确认后申请单未进入 待调研(7)/已分包",
    )
    assert_status(str(record.get("status")), "7", "S05 分包确认后状态应为 7 待调研")

    # 验证调研项目自动生成（列表页可见该申请单号）
    survey_frame = session.open_module(SURVEY_MODULE_URL, "调研项目管理", "0000001000001")
    survey_frame.wait_for_timeout(2500)
    body = survey_frame.locator("body").inner_text(timeout=10000)
    if ctx["request_code"] not in body:
        raise AssertionError(
            f"调研项目管理未找到申请单 {ctx['request_code']}；页面文本：{body[:300]!r}"
        )
    ctx["survey_project_verified"] = True
    print("[S05] 状态=7 待调研，调研项目已生成 OK")
    return ctx
