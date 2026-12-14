"""S10 资格性审查：干事初审 → 提交主任审批 → 主任评审（页面状态驱动，可续跑）。

2026-12-10 起：
- 送主任审批不再点名选人（`#pickSurveyDirectorSelect` 已删除），提交前只有一条确认；
- 供应商响应门槛为 3 家（`MIN_REPLY_COUNT`）；
- 主任评审入口仍是调研结果详情页的【一键通过】/【提交评审结论】，但其可用性取决于
  后端返回的 `canDirectorReview`（2026-12-11 起按「承办部门主任角色 + 归口部门匹配 + state=10」
  判定，不再比对已停写的 `hp_survey_round.director_user_id`）。
"""
from __future__ import annotations

import time
from datetime import datetime

from core.assert_helper import assert_true
from flows import ui_state
from pages.survey_result import SurveyResultPage


def wait_survey_deadline(ctx: dict, timeout_s: int = 240) -> None:
    """等到调研征集截止（结果审查的前置条件：截止后才能审核）。"""
    end_text = ctx.get("survey_end_time")
    if not end_text:
        return
    end_dt = datetime.strptime(str(end_text)[:19], "%Y-%m-%d %H:%M:%S")
    deadline = time.time() + timeout_s
    while datetime.now() <= end_dt:
        if time.time() > deadline:
            raise TimeoutError(f"等待调研截止超时（截止时间 {end_text}）")
        remain = (end_dt - datetime.now()).total_seconds()
        print(f"[S10] 等待调研征集截止：还剩 {remain:.0f}s")
        time.sleep(min(10, max(1, remain + 1)))


def s10_review(applicant_session, director_session, ctx: dict) -> dict:
    """完成资格性审查，页面状态 调研中 → 待部门主任审批 → 待完善论证信息。"""
    project = ctx["project_name"]
    state = ui_state.survey_state(applicant_session, project)
    if state == ui_state.SV_WAIT_INFO:  # 4：已进入论证阶段
        print(f"[S10] 已进入论证阶段（列表状态={state}），跳过审查")
        ctx["reviewed"] = True
        return ctx

    # 0) 征集截止后才能审核
    wait_survey_deadline(ctx)

    # 1) 干事初审 + 2) 提交主任审批（幂等：已提交/已审过则跳过）
    if state in (ui_state.SV_SURVEYING, "待部门干事审批"):
        handler_page = SurveyResultPage(applicant_session)
        handler_page.search(project)
        detail = handler_page.open_detail(project)
        passed = handler_page.handler_pass_all(detail)
        print(f"[S10] 干事初审通过 {passed} 家（已合格的跳过）")

        handler_page.submit_to_director()
        state = ui_state.wait_survey_state(
            applicant_session, project, (ui_state.SV_WAIT_DIRECTOR,),
            timeout_s=40, src="S10 提交主任审批后")
        print(f"[S10] 已提交主任审批，列表状态={state}")
    elif state != ui_state.SV_WAIT_DIRECTOR:
        raise AssertionError(f"S10 无法识别的调研项目状态：{state!r}（期望 调研中/待部门干事审批/待部门主任审批）")

    # 3) 主任评审（一键通过 + 提交评审结论）
    if state == ui_state.SV_WAIT_DIRECTOR:
        director_page = SurveyResultPage(director_session)
        director_page.search(project)
        detail = director_page.open_detail(project)
        director_page.director_pass_all(detail)
        director_page.director_finish(detail)
        state = ui_state.wait_survey_state(
            applicant_session, project, (ui_state.SV_WAIT_INFO,),
            timeout_s=40, src="S10 主任提交评审结论后")
        print(f"[S10] 资格性审查完成，列表状态={state} OK")
    else:
        assert_true(state == ui_state.SV_WAIT_INFO, f"S10 结束后状态异常：{state!r}")
        print(f"[S10] 资格性审查已完成（列表状态={state}），跳过主任评审")

    ctx["reviewed"] = True

    # 清理评审详情弹窗，避免遮挡后续页面
    from core import browser as browser_helpers

    browser_helpers.close_all_layers(applicant_session.page)
    browser_helpers.close_all_layers(director_session.page)
    return ctx
