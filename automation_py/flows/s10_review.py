"""S10 资格性审查：干事逐家通过 → 提交主任 → 主任一键通过 → 提交结论（纯 UI 状态判定）。"""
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
    # 0) 征集截止后才能审核
    wait_survey_deadline(ctx)

    # 1) 干事初审
    handler_page = SurveyResultPage(applicant_session)
    handler_page.search(ctx["project_name"])
    detail = handler_page.open_detail(ctx["project_name"])
    passed = handler_page.handler_pass_all(detail)
    assert_true(passed >= 1, f"未完成任何供应商初审（passed={passed}）")
    print(f"[S10] 干事初审通过 {passed} 家")

    # 2) 提交主任审批（主任账号取自账号配置，不写死）
    handler_page.submit_to_director()
    ui_state.wait_survey_state(
        applicant_session, ctx["project_name"], (ui_state.SV_WAIT_DIRECTOR,),
        timeout_s=30, src="S10 提交主任审批后")
    print("[S10] 已提交主任审批，列表状态=待部门主任审批")

    # 3) 主任一键通过 + 提交结论
    director_page = SurveyResultPage(director_session)
    director_page.search(ctx["project_name"])
    detail = director_page.open_detail(ctx["project_name"])
    director_page.director_pass_all(detail)
    director_page.director_finish(detail)

    ui_state.wait_survey_state(
        applicant_session, ctx["project_name"], (ui_state.SV_WAIT_INFO,),
        timeout_s=40, src="S10 主任提交评审结论后")
    print(f"[S10] 资格性审查完成，列表状态={ui_state.SV_WAIT_INFO} OK")
    ctx["reviewed"] = True

    # 清理评审详情弹窗，避免遮挡后续页面
    from core import browser as browser_helpers

    browser_helpers.close_all_layers(applicant_session.page)
    browser_helpers.close_all_layers(director_session.page)
    return ctx

