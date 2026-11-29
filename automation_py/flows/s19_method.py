"""S19 采购方式分配 + BT6（纯 UI）：承办干事提交 → 承办主任 → 采购办主任（按需选评标方式）→ 院办主任。

页面状态信号：采购申请列表 待分配采购方式 → 待发起采购执行；BT6 待办按“采购方式审批 + 任务名称”定位。
"""
from __future__ import annotations

from pathlib import Path

from core.assert_helper import assert_true
from core.procurement_method import resolve
from flows import ui_state
from flows.approval_ui import approve_task, todo_node, wait_todo
from flows.common import wait_until

BT6_PROCESS = "采购方式审批"


def s19_method(applicant_session, director_session, procurement_director_session,
               office_director_session, ctx: dict) -> dict:
    status_text = ui_state.request_status(applicant_session, ctx["project_name"])
    if status_text == ui_state.REQ_WAIT_EXECUTION:
        print("[S19] 当前状态 待发起采购执行，采购方式已审批完成，跳过")
        return ctx
    assert_true(status_text == ui_state.REQ_WAIT_METHOD,
                f"S19 前置状态应为 待分配采购方式，实际 {status_text!r}")

    selection = resolve({"governmentProcurement": ctx.get("government_procurement", "否")}, ctx)
    print(f"[S19] 采购方式：{selection.category}/{selection.method} {selection.name}"
          + (f"，议比价方式={selection.in_hospital_price_type}" if selection.in_hospital_price_type else ""))

    basis = ctx.get("procurement_basis") or (
        f"自动化测试：根据项目属性、申请总金额和项目实际情况，选择{selection.name}。")
    from pages.procurement_method import ProcurementMethodPage

    method_page = ProcurementMethodPage(applicant_session)
    already_submitted = method_page.is_assigned(ctx["request_code"])
    if already_submitted:
        print("[S19] 采购方式已在审批中，跳过提交，直接办理 BT6")
    else:
        attachment = ""
        if selection.uniqueness_attachment:
            path = Path(selection.uniqueness_attachment)
            if not path.is_file():
                raise FileNotFoundError(f"唯一性论证会议纪要文件不存在：{path}")
            attachment = str(path)
        method_page.assign(
            ctx["request_code"], selection.category, selection.method, basis,
            in_hospital_price_type=selection.in_hospital_price_type or "",
            attachment_path=attachment,
        )
        print(f"[S19] 采购方式已提交（{selection.name}），进入 BT6")

    # BT6 三节点（任务名称关键字按页面待办行文本匹配）
    bid_form = selection.bid_evaluation_form if selection.needs_bid_evaluation_form else ""
    nodes = [
        ("node1", "承办部门主任", director_session, "自动化测试-方式分配主任审批通过", ""),
        ("node2", "采购办主任", procurement_director_session, "自动化测试-采购办主任审批", bid_form),
        ("node3", "医院办公室主任", office_director_session, "自动化测试-院办主任审批", ""),
    ]
    done_nodes = ctx.setdefault("bt6_done", [])
    for pos, (key, label, session, comment, form) in enumerate(nodes):
        if key in done_nodes:
            print(f"[S19] BT6 {label} 已办理过，跳过")
            continue
        node = todo_node(request_code=ctx["request_code"], process_name=BT6_PROCESS,
                         task_name=label)
        try:
            wait_todo(session, node, timeout_s=40)
        except LookupError:
            if _later_node_exists(nodes[pos + 1:], ctx["request_code"]):
                print(f"[S19] BT6 {label} 待办已消失且后续节点已出现，视为已办理，跳过")
                done_nodes.append(key)
                continue
            raise
        approve_task(session, node, comment, bid_evaluation_form=form, ctx=ctx)
        done_nodes.append(key)

    ui_state.wait_request_status(
        applicant_session, ctx["project_name"], (ui_state.REQ_WAIT_EXECUTION,),
        timeout_s=60, src="S19 BT6 通过后")
    print(f"[S19] 采购方式审批通过（{selection.name}），状态={ui_state.REQ_WAIT_EXECUTION} OK")
    ctx["purchase_method"] = selection.method
    ctx["purchase_method_name"] = selection.name
    return ctx


def _later_node_exists(later_nodes, request_code: str) -> bool:
    """重试场景：本节点已办完、后续节点待办已出现 → 视为本节点已完成。"""
    from pages.approval_workbench import ApprovalWorkbenchPage

    if not later_nodes:
        return False
    try:
        page = ApprovalWorkbenchPage(later_nodes[0][2])
        page.find_todo_index(request_code=request_code, process_name=BT6_PROCESS,
                             task_name=later_nodes[0][1], timeout_s=8)
        return True
    except Exception:  # noqa: BLE001
        return False
