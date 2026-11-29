"""S17 终稿确认（纯 UI）：审计通过后如有“审计通过待二次确认”，在编制页确认并再走 BT14 → 待审查。

普通自主采购流程审计通过后直接进入 19 待审查与方式分配，此时 S17 跳过。
"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from flows.approval_ui import approve_task, todo_node, wait_todo

BT14_PROCESS = "编制文件审批"
BT14_TASK = "承办部门主任审批"
SECOND_CONFIRM_LABEL = "审计通过待二次确认"


def s17_final_confirmation(session, director_session, ctx: dict) -> dict:
    status_text = ui_state.request_status(session, ctx["project_name"])
    skip_states = (ui_state.REQ_WAIT_REVIEW, ui_state.REQ_REVIEWING, ui_state.REQ_WAIT_METHOD,
                   ui_state.REQ_WAIT_EXECUTION, ui_state.REQ_PURCHASING)
    if status_text in skip_states:
        print(f"[S17] 当前状态 {status_text}，新流程无需二次确认，跳过")
        return ctx
    assert_true(status_text in (SECOND_CONFIRM_LABEL, ui_state.REQ_REQUIREMENT_APPROVING),
                f"S17 前置状态应为 {SECOND_CONFIRM_LABEL}/编制文件审批中，实际 {status_text!r}")

    if status_text == SECOND_CONFIRM_LABEL:
        from pages.procurement_requirement import ProcurementRequirementPage

        state = ProcurementRequirementPage(session).second_confirm(ctx["request_code"])
        print(f"[S17] 终稿确认已提交（UI），列表状态：{state}")
        ui_state.wait_request_status(
            session, ctx["project_name"], (ui_state.REQ_REQUIREMENT_APPROVING,),
            timeout_s=30, src="S17 终稿确认后")
        print(f"[S17] 终稿确认已提交，状态={ui_state.REQ_REQUIREMENT_APPROVING}")
    else:
        print("[S17] 状态 编制文件审批中：终稿确认已提交，直接办理主任审批")

    node = todo_node(request_code=ctx["request_code"], process_name=BT14_PROCESS,
                     task_name=BT14_TASK)
    wait_todo(director_session, node, timeout_s=40)
    approve_task(director_session, node, "自动化测试-终稿确认通过", ctx=ctx)
    final_text = ui_state.wait_request_status(
        session, ctx["project_name"], (ui_state.REQ_WAIT_REVIEW,),
        timeout_s=40, src="S17 终稿确认审批后")
    print(f"[S17] 主任审批通过，状态={final_text}（待审查与方式分配）OK")
    return ctx
