"""S06 完善调研信息：联系电话/起止时间/概况 + 三类评审指标（纯 UI）。"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from flows.common import wait_until


def s06_survey_info(session, ctx: dict) -> dict:
    """完善调研信息并保存，以列表出现“编辑公告”作为完善成功的页面信号。"""
    page = ui_state.survey_page(session)
    page.search(ctx["project_name"])
    if page.has_action(ctx["project_name"], "编辑公告"):
        print("[S06] 调研信息已是完善状态，跳过保存")
        return ctx

    assert_true(page.has_action(ctx["project_name"], "完善信息")
                or page.has_action(ctx["project_name"], "编辑"),
                "调研项目列表未出现“完善信息/编辑”操作")

    edit_frame = page.open_edit(ctx["project_name"])
    start, end = page.fill_edit(edit_frame, end_minutes=ctx.get("survey_end_minutes", 7 * 24 * 60),
                                project_name=ctx["project_name"])
    page.save_edit()
    ctx["survey_end_time"] = end

    wait_until(
        lambda: page.has_action(ctx["project_name"], "编辑公告"),
        timeout_s=60,
        message="保存调研信息后列表未出现“编辑公告”（信息未完善）",
    )
    print(f"[S06] 调研信息已保存，征集截止={end}，列表出现“编辑公告” OK")
    return ctx
