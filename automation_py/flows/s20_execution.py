"""S20 采购执行申请 + BT13（纯 UI）：草稿提交 → BT13 各节点 → 采购申请 采购中 / 执行项目 审批通过。

2026-12-08 起线上 BT13 改为 6 节点（紧急短链 <3万 仍是 5 节点）：
  承办部门主任审批 → 承办部门分管院领导审批 → 采购办主任审批 → 分管领导审批 → 分管院领导审批
  → 采购办主任指定采购办干事（末节点：只选人，没有通过/驳回）
「选采购办干事」的位置随类别不同（线上 WorkflowServiceImpl#isPurchaseExecutionHandlerSelectionTask）：
  紧急短链(<3万) 在「采购办主任审批」；普通/紧急≥3万 在末节点。
本地参考栈仍是 5 节点（选人挂在采购办主任审批），所以节点表按新流程列全，缺失的节点自动跳过。
"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state
from flows.approval_ui import approve_task, todo_node, wait_todo

BT13_PROCESS = "BT13采购执行申请审批"


def _bt13_nodes(sessions: dict) -> list[dict]:
    """BT13 节点表：定位参数 + 办理方式（任务名称用关键字，页面按“包含”匹配）。

    mode=approve：点通过 + 提交；mode=assign_handler：只选人 + 提交（无通过/驳回）。
    handler=required/optional/none：本节点是否/可能选采购办干事。
    """
    return [
        {"key": "node1", "task": "承办部门主任审批", "session": sessions["director"],
         "comment": "自动化测试-执行申请主任审批", "mode": "approve", "handler": "none"},
        {"key": "node2", "task": "承办部门分管院领导审批", "session": sessions["dept_leader"],
         "comment": "自动化测试-分管院领导审批", "mode": "approve", "handler": "none"},
        # 紧急短链(<3万)在本节点选人；普通/紧急≥3万 没有选人框
        {"key": "node3", "task": "采购办主任审批", "session": sessions["procurement_director"],
         "comment": "自动化测试-采购办主任审批", "mode": "approve", "handler": "optional"},
        {"key": "node4", "task": "分管领导审批", "session": sessions["vice_leader"],
         "comment": "自动化测试-分管领导审批", "mode": "approve", "handler": "none"},
        {"key": "node5", "task": "分管院领导审批", "session": sessions["vice_president"],
         "comment": "自动化测试-分管院领导审批", "mode": "approve", "handler": "none"},
        # 末节点：只指定采购办干事（没有通过/驳回按钮）
        {"key": "node6", "task": "采购办主任指定采购办干事",
         "session": sessions["procurement_director"],
         "comment": "自动化测试-指定采购办干事", "mode": "assign_handler", "handler": "required"},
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
    ctx["execution_project_code"] = project_code
    print(f"[S20] 执行草稿：{project_code} {ctx['project_name']}")

    state = exec_page.submit(ctx["project_name"])
    print(f"[S20] 已在执行申请页提交审批（UI），状态：{state}")
    print("[S20] 已提交执行审批，进入 BT13")

    handler_keyword = ctx.get("execution_handler") or "采购办经办人"
    sessions = {
        "director": director_session,
        "dept_leader": dept_leader_session,
        "procurement_director": procurement_director_session,
        "vice_leader": vice_leader_session,
        "vice_president": vice_president_session,
    }
    nodes = _bt13_nodes(sessions)
    done_nodes = ctx.setdefault("bt13_done", [])
    for pos, node in enumerate(nodes):
        if node["key"] in done_nodes:
            print(f"[S20] BT13 {node['task']} 已办理过，跳过")
            continue
        try:
            _wait_bt13(node, ctx)
        except LookupError:
            if node["mode"] == "assign_handler" and _purchasing_started(applicant_session, ctx):
                # 旧流程（5 节点）没有末节点，上一节点通过后申请单已直接到采购中
                print(f"[S20] 旧流程无「{node['task']}」节点且申请单已到采购中，跳过")
                done_nodes.append(node["key"])
                continue
            if _later_bt13_exists(nodes[pos + 1:], ctx):
                print(f"[S20] BT13 {node['task']} 待办已消失且后续节点已出现，视为已办理，跳过")
                done_nodes.append(node["key"])
                continue
            raise
        _complete_bt13(node, handler_keyword, ctx)
        done_nodes.append(node["key"])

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


def _wait_bt13(node: dict, ctx: dict) -> None:
    """等该节点的待办行：先按申请单号，退化为执行项目号（BT13 行可能显示 EP-…）。"""
    try:
        wait_todo(node["session"], _node_task(node, ctx), timeout_s=40)
    except LookupError:
        # 只换成执行项目号再试；不能“只按流程+任务名”找，否则会命中别人单据的同名待办
        wait_todo(node["session"],
                  todo_node(process_name=BT13_PROCESS, task_name=node["task"],
                            request_codes=(ctx.get("execution_project_code", ""),)),
                  timeout_s=15)


def _node_task(node: dict, ctx: dict) -> dict:
    return todo_node(request_code=ctx["request_code"], process_name=BT13_PROCESS,
                     task_name=node["task"],
                     request_codes=(ctx.get("execution_project_code", ""),))


def _complete_bt13(node: dict, handler_keyword: str, ctx: dict) -> None:
    """按节点类型办理：普通审批 / 审批+可能选人 / 仅指定干事。"""
    task = _node_task(node, ctx)
    if node["mode"] == "assign_handler":
        approve_task(node["session"], task, node["comment"], handler_keyword=handler_keyword,
                     assign_only=True, handler_required=True)
        print(f"[S20] 采购办主任已指定执行经办人：{handler_keyword}")
        return
    if node["handler"] == "optional":
        approve_task(node["session"], task, node["comment"], handler_keyword=handler_keyword,
                     handler_required=False)
        print(f"[S20] {node['task']}审批通过")
        return
    approve_task(node["session"], task, node["comment"])
    print(f"[S20] {node['task']}审批通过")


def _purchasing_started(applicant_session, ctx: dict) -> bool:
    try:
        return ui_state.request_status(applicant_session, ctx["project_name"]) == ui_state.REQ_PURCHASING
    except Exception:  # noqa: BLE001 - 读状态失败按“未完成”处理，让主流程报错
        return False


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


def _later_bt13_exists(later_nodes: list[dict], ctx: dict) -> bool:
    from pages.approval_workbench import ApprovalWorkbenchPage

    for node in later_nodes:
        try:
            page = ApprovalWorkbenchPage(node["session"])
            page.find_todo_index(request_code=ctx["request_code"], process_name=BT13_PROCESS,
                                 task_name=node["task"], timeout_s=8,
                                 request_codes=(ctx.get("execution_project_code", ""),))
            return True
        except Exception:  # noqa: BLE001 - 单个节点探测失败继续看下一个
            continue
    return False
