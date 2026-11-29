"""S15 采购需求文件编制（纯 UI）：编制页在线编辑并推送主任审批 → BT14 → 待审计。

页面状态信号：采购申请列表 待编制采购需求文件 → 编制文件审批中 → 待审计（或直接待审查）。
"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from flows.approval_ui import approve_task, todo_node, wait_todo

BT14_PROCESS = "编制文件审批"
BT14_TASK = "承办部门主任审批"


def s15_requirement(session, director_session, ctx: dict) -> dict:
    """编制采购需求书并提交 BT14，最终申请单进入待审计/待审查。"""
    status_text = ui_state.request_status(session, ctx["project_name"])
    if status_text not in (ui_state.REQ_WAIT_REQUIREMENT, ui_state.REQ_REQUIREMENT_APPROVING):
        print(f"[S15] 当前状态 {status_text}，编制阶段无需处理，跳过")
        return ctx

    government = str(ctx.get("government_procurement", "否")) in ("是", "1", "true", "True")
    if status_text == ui_state.REQ_WAIT_REQUIREMENT:
        from pages.procurement_requirement import ProcurementRequirementPage

        state = ProcurementRequirementPage(session).edit_and_submit(
            ctx["request_code"], government)
        print(f"[S15] 已在编制页保存并推送主任审批（UI），列表状态：{state}")
        ui_state.wait_request_status(
            session, ctx["project_name"], (ui_state.REQ_REQUIREMENT_APPROVING,),
            timeout_s=30, src="S15 提交编制审批后")
        print(f"[S15] 已提交编制文件审批，状态={ui_state.REQ_REQUIREMENT_APPROVING}")
    else:
        print(f"[S15] 状态 {status_text}：跳过创建，直接办理主任审批")

    node = todo_node(request_code=ctx["request_code"], process_name=BT14_PROCESS,
                     task_name=BT14_TASK)
    wait_todo(director_session, node, timeout_s=40)
    approve_task(director_session, node, "自动化测试-编制文件审批通过", ctx=ctx)
    approved = ui_state.wait_request_status(
        session, ctx["project_name"],
        (ui_state.REQ_WAIT_AUDIT, ui_state.REQ_WAIT_REVIEW, ui_state.REQ_REVIEWING,
         ui_state.REQ_WAIT_METHOD),
        timeout_s=40, src="S15 主任审批通过后")
    print(f"[S15] 主任审批通过，状态={approved} OK")
    return ctx
