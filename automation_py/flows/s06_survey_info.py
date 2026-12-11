"""S06 完善调研信息：联系电话/项目概况 + 质量安全指标（纯 UI）。

2026-12-10 市场调研一期改造后：
- 调研起止时间不在本步骤填写（移到 S07 的「设置时间」弹窗）；
- 评审指标改为「质量安全指标」，三类合计至少一条即可（自动化仍三类各填一条）。
"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from flows.common import wait_until


def s06_survey_info(session, ctx: dict) -> dict:
    """完善调研信息并保存，以列表出现“编辑公告”作为完善成功的页面信号。"""
    page = ui_state.survey_page(session)
    page.search(ctx["project_name"])
    state = page.state_of(ctx["project_name"])
    # 幂等：已完善（有编辑公告）或已越过草稿状态（公告提交/主任审核/待发布/调研中）都跳过
    if page.has_action(ctx["project_name"], "编辑公告") or state != "待调研":
        print(f"[S06] 调研信息已是完善状态（列表状态={state}），跳过保存")
        return ctx

    assert_true(page.has_action(ctx["project_name"], "完善信息")
                or page.has_action(ctx["project_name"], "编辑"),
                "调研项目列表未出现“完善信息/编辑”操作")

    edit_frame = page.open_edit(ctx["project_name"])
    page.fill_edit(edit_frame, project_name=ctx["project_name"])
    page.save_edit()

    wait_until(
        lambda: page.has_action(ctx["project_name"], "编辑公告"),
        timeout_s=60,
        message="保存调研信息后列表未出现“编辑公告”（信息未完善）",
    )
    print("[S06] 调研信息已保存，列表出现“编辑公告” OK")
    return ctx
