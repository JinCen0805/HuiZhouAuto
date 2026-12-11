"""S18 采购需求审查（纯 UI）：承办主任选审查方式 → 财务/审计/采购并行审查 → 纪检主任终审。

页面状态信号：采购申请列表 待审查与方式分配 → 采购需求审查中 → 待分配采购方式。
"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state


def s18_review(applicant_session, director_session, finance_session, audit_session,
               procurement_session, jjjc_session, ctx: dict) -> dict:
    status_text = ui_state.request_status(applicant_session, ctx["project_name"])
    if status_text == ui_state.REQ_WAIT_METHOD:
        # 2026-12-10 起承办干事可「跳过需求审查」，跳过成功后直接进入待分配采购方式
        print(f"[S18] 状态={status_text}（需求审查已跳过/已完成），跳过三方审查")
        return ctx
    assert_true(status_text in (ui_state.REQ_WAIT_REVIEW, ui_state.REQ_REVIEWING),
                f"S18 前置状态应为 待审查与方式分配/采购需求审查中，实际 {status_text!r}")

    from pages.demand_review import DemandReviewPage

    if status_text == ui_state.REQ_WAIT_REVIEW:
        DemandReviewPage(applicant_session).initiate(ctx["request_code"])
        print("[S18] 已发起需求审查（UI）")
        ui_state.wait_request_status(
            applicant_session, ctx["project_name"], (ui_state.REQ_REVIEWING,),
            timeout_s=30, src="S18 发起审查后")
        print(f"[S18] 已进入需求审查中，状态={ui_state.REQ_REVIEWING}")

    for name, session in (("承办部门主任", director_session), ("财务部", finance_session),
                          ("审计部", audit_session), ("采购部", procurement_session),
                          ("纪检主任", jjjc_session)):
        DemandReviewPage(session).review(ctx["request_code"])
        print(f"[S18] {name}审查通过（UI）")

    final_text = ui_state.wait_request_status(
        applicant_session, ctx["project_name"], (ui_state.REQ_WAIT_METHOD,),
        timeout_s=40, src="S18 审查通过后")
    print(f"[S18] 三阶段审查通过（UI），状态={final_text}（待分配采购方式）OK")
    return ctx
