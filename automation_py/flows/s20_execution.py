"""S20 采购执行申请 + BT13（纯 UI）：草稿提交 → 承办主任 → 分管院领导 → 采购办主任（选经办人）
→ 分管领导 → 分管院领导 → 采购申请 采购中 / 执行项目 审批通过。"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from flows.approval_ui import approve_task, todo_node, wait_todo
from flows.common import wait_until

BT13_PROCESS = "BT13采购执行申请审批"


def _bt13_nodes(request_code: str, project_code: str) -> list[tuple[str, str, object, str, bool]]:
    """BT13 待办定位参数（任务名称用关键字，页面按“包含”匹配）。"""
    return [
        ("node1", "承办部门主任", None, "自动化测试-执行申请主任审批", False),
        ("node2", "承办部门分管院领导", None, "自动化测试-分管院领导审批", False),
        ("node3", "采购办主任", None, "自动化测试-采购办主任审批", True),
        ("node4", "分管领导", None, "自动化测试-分管领导审批", False),
        ("node5", "分管院领导", None, "自动化测试-分管院领导审批", False),
    ]


def s20_execution(applicant_session, director_session, dept_leader_session,
                  procurement_director_session, vice_leader_session,
                  vice_president_session, ctx: dict) -> dict:
    from pages.execution_apply import ExecutionApplyPage

    status_text = ui_state.request_status(applicant_session, ctx["project_name"])
    if status_text == ui_state.REQ_PURCHASING:
        print("[S20] 当前状态 采购中，采购前置已完成，跳过")
        _wait_execution_approved(applicant_session, ctx)
        ctx["procurement_started"] = True
        return ctx
    assert_true(status_text == ui_state.REQ_WAIT_EXECUTION,
                f"S20 前置状态应为 待发起采购执行，实际 {status_text!r}")

    exec_page = ExecutionApplyPage(applicant_session)
    exec_page.search(ctx["project_name"])
    project_code = exec_page.code_of(ctx["project_name"])
    print(f"[S20] 执行草稿：{project_code} {ctx['project_name']}")

    state = exec_page.submit(ctx["project_name"])
    print(f"[S20] 已在执行申请页提交审批（UI），状态：{state}")
    print("[S20] 已提交执行审批，进入 BT13")

    handler_keyword = ctx.get("execution_handler") or "采购办经办人"
    nodes = _bt13_nodes(ctx["request_code"], project_code)
    sessions = [director_session, dept_leader_session, procurement_director_session,
                vice_leader_session, vice_president_session]
    done_nodes = ctx.setdefault("bt13_done", [])
    for pos, (key, label, _ignored, comment, need_handler) in enumerate(nodes):
        if key in done_nodes:
            print(f"[S20] BT13 {label} 已办理过，跳过")
            continue
        session = sessions[pos]
        node = todo_node(request_code=ctx["request_code"], process_name=BT13_PROCESS,
                         task_name=label)
        try:
            wait_todo(session, node, timeout_s=40)
        except LookupError:
            # BT13 行的申请编号可能退化为执行项目编号，或本节点已办完 → 用流程+任务名称再判定
            node = todo_node(request_code="", process_name=BT13_PROCESS, task_name=label)
            try:
                wait_todo(session, node, timeout_s=10)
            except LookupError:
                if _later_bt13_exists(nodes[pos + 1:], sessions):
                    print(f"[S20] BT13 {label} 待办已消失且后续节点已出现，视为已办理，跳过")
                    done_nodes.append(key)
                    continue
                raise
        if need_handler:
            approve_task(session, node, comment, handler_keyword=handler_keyword, ctx=ctx)
            print(f"[S20] 采购办主任已指定执行经办人：{handler_keyword}")
        else:
            approve_task(session, node, comment, ctx=ctx)
            print(f"[S20] {label}审批通过")
        done_nodes.append(key)

    ui_state.wait_request_status(
        applicant_session, ctx["project_name"], (ui_state.REQ_PURCHASING,),
        timeout_s=90, src="S20 BT13 通过后")
    print(f"[S20] 采购执行审批通过，申请单状态={ui_state.REQ_PURCHASING}")

    # 工作台模块切换会隐藏执行申请模块，重新打开后再读执行项目状态
    _wait_execution_approved(applicant_session, ctx)
    print("[S20] 执行项目已离开审批中，状态=审批通过 OK")

    ui_state.clear_cache()
    ctx["procurement_started"] = True
    ctx["execution_project_code"] = project_code
    return ctx


def _wait_execution_approved(applicant_session, ctx: dict, timeout_s: int = 180) -> None:
    """执行项目 A4→A6 由同步任务异步推进：列表数据是快照，每次轮询都要重新搜索。"""
    import time

    from pages.execution_apply import ExecutionApplyPage

    exec_page = ExecutionApplyPage(applicant_session)
    deadline = time.time() + timeout_s
    last = ""
    while time.time() < deadline:
        exec_page.search(ctx["project_name"])
        last = exec_page.state_of(ctx["project_name"])
        if last == "审批通过":
            return
        time.sleep(3)
    raise AssertionError(f"采购申请已到采购中，但执行项目仍停在审批中（最后状态 {last!r}）")


def _later_bt13_exists(later_nodes, sessions) -> bool:
    from pages.approval_workbench import ApprovalWorkbenchPage

    for pos, (key, label, _ignored, _comment, _need) in enumerate(later_nodes):
        try:
            page = ApprovalWorkbenchPage(sessions[pos])
            page.find_todo_index(request_code="", process_name=BT13_PROCESS,
                                 task_name=label, timeout_s=8)
            return True
        except Exception:  # noqa: BLE001
            continue
    return False
