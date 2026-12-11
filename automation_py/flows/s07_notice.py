"""S07 调研公告：编辑公告 → 提交主任审核 → 主任审核通过 → 设置时间发布。

2026-12-10 市场调研一期改造后的真实流程（与旧流程「编辑公告 → 定时发布」不同）：

1. 干事：「编辑公告」弹窗 →【保存并提交主任审核】→ 确认；项目进入 state=13
   「待主任审核内容」，同时起 BT26 主任审核待办；
2. 承办部门主任（HANDLING_DEPT_DIRECTOR）：列表行【审核调研公告】→【审核通过】→ 确认；
   项目进入 state=3「待发布调研公告」；
3. 干事：列表行【设置时间】→ 填调研起止时间 →【发布】→ 确认；
   开始时间已过 → 立即发布；否则定时发布（后端定时任务扫描，最长约 60s）→ state=2「调研中」。

调研征集截止时间在**发布前**才确定，因此 `ctx["survey_end_time"]` 由本步骤写入，
供 S10 等「征集截止后才能审核」的步骤使用。
"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from pages.survey_project import survey_time_window

SV_WAIT_PUBLISH = "待发布调研公告"


def s07_notice(session, ctx: dict, director_session=None) -> dict:
    """按列表状态幂等推进：提交主任审核 → 主任审核 → 设置时间发布 → 调研中。"""
    page = ui_state.survey_page(session)
    page.search(ctx["project_name"])
    state = page.state_of(ctx["project_name"])
    print(f"[S07] 当前调研项目状态：{state or '（空）'}")

    if state == ui_state.SV_SURVEYING:
        print("[S07] 调研公告已发布（调研中），跳过")
        ctx["survey_published"] = True
        return ctx

    # 1) 干事提交公告到主任审核（已提交/已审核过则跳过）
    if state in (ui_state.SV_WAIT_NOTICE_AUDIT, SV_WAIT_PUBLISH):
        print(f"[S07] 公告已提交过主任审核（当前 {state}），跳过提交")
    else:
        assert_true(page.has_action(ctx["project_name"], "编辑公告"),
                    "调研项目列表未出现“编辑公告”操作（S06 未完成？）")
        page.open_notice(ctx["project_name"])
        message = page.submit_notice_for_audit()
        if message:
            print(f"[S07] 提交主任审核提示：{message}")
        state = ui_state.wait_survey_state(
            session, ctx["project_name"], (ui_state.SV_WAIT_NOTICE_AUDIT,),
            timeout_s=40, src="S07 提交主任审核后")
        print(f"[S07] 公告已提交主任审核，列表状态={state}")

    # 2) 承办部门主任审核公告
    if state == ui_state.SV_WAIT_NOTICE_AUDIT:
        assert_true(director_session is not None,
                    "S07 需要承办部门主任会话（账号配置缺少 director）")
        director_page = ui_state.survey_page(director_session)
        director_page.search(ctx["project_name"])
        assert_true(director_page.has_action(ctx["project_name"], "审核调研公告"),
                    "主任的调研项目列表未出现“审核调研公告”（角色/归口部门不匹配？）")
        message = director_page.approve_notice_audit(ctx["project_name"])
        if message:
            print(f"[S07] 主任审核提示：{message}")
        state = ui_state.wait_survey_state(
            session, ctx["project_name"], (SV_WAIT_PUBLISH,),
            timeout_s=40, src="S07 主任审核通过后")
        print(f"[S07] 主任已审核通过，列表状态={state}")

    # 3) 干事设置调研时间并发布
    start, end = survey_time_window(end_minutes=ctx.get("survey_end_minutes", 1.5))
    page.search(ctx["project_name"])
    assert_true(page.has_action(ctx["project_name"], "设置时间"),
                "调研项目列表未出现“设置时间”操作（主任审核未通过？）")
    message = page.set_time_and_publish(ctx["project_name"], start, end)
    if message:
        print(f"[S07] 发布提示：{message}")
    ctx["survey_start_time"], ctx["survey_end_time"] = start, end

    # 定时发布由后端定时任务扫描生效（最长约 60s），页面状态变为调研中
    ui_state.wait_survey_state(
        session, ctx["project_name"], (ui_state.SV_SURVEYING,),
        timeout_s=120, src="S07 公告发布后")
    print(f"[S07] 调研公告已发布，列表状态=调研中，征集截止={end}")
    ctx["survey_published"] = True
    return ctx
