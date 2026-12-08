"""审批节点办理（纯 UI）：审批工作台待办列表 → 办理 → 通过 → 提交。

调用方按“申请编号 + 流程名称 + 任务名称”定位待办行（页面可读字段），不依赖 list_todo 接口。
"""
from __future__ import annotations

from flows import ui_state

WORKBENCH_URL = "procurementWorkbench/index.html"
_WB_PAGES: dict[int, object] = {}


def _workbench(session):
    """复用同一会话的审批工作台页（模块被切走/隐藏时自动重新打开）。"""
    from pages.approval_workbench import ApprovalWorkbenchPage

    page = _WB_PAGES.get(id(session))
    if page is None or not ui_state._frame_alive(session, page, WORKBENCH_URL):
        page = ApprovalWorkbenchPage(session)
        _WB_PAGES[id(session)] = page
    return page


def todo_node(request_code: str = "", process_name: str = "", task_name: str = "",
              request_codes: tuple[str, ...] = ()) -> dict:
    """待办定位参数（页面字段）：单号匹配 + 流程名称/任务名称包含。

    request_codes：额外可接受的单号，例如 BT13 待办行可能显示执行项目号（EP-…）。
    """
    return {"request_code": request_code, "process_name": process_name,
            "task_name": task_name, "request_codes": request_codes}


def wait_todo(session, node: dict, timeout_s: int = 60) -> dict:
    """等审批工作台出现该待办行（纯 UI），返回 node 供 approve_task 使用。"""
    page = _workbench(session)
    page.find_todo_index(request_code=node.get("request_code", ""),
                         process_name=node.get("process_name", ""),
                         task_name=node.get("task_name", ""),
                         timeout_s=timeout_s,
                         request_codes=tuple(node.get("request_codes") or ()))
    return node


def approve_task(session, task: dict, comment: str, *, extra_form: dict | None = None,
                 bid_evaluation_form: str = "", handler_user_id: str = "",
                 handler_keyword: str = "", assign_only: bool = False,
                 handler_required: bool = True, ctx: dict | None = None) -> str:
    """办理一条待办任务（通过）。task 为 wait_todo/todo_node 返回的定位参数。

    assign_only：节点只指定人员、没有通过/驳回（BT13 末节点）；
    handler_required=False：本节点可能没有选人框（BT13 采购办主任审批只在紧急短链出现）。
    """
    page = _workbench(session)
    msg = page.complete_ui(
        request_code=task.get("request_code", ""),
        process_name=task.get("process_name", ""),
        task_name=task.get("task_name", ""),
        comment=comment,
        bid_evaluation_form=bid_evaluation_form,
        handler_keyword=handler_keyword,
        handler_user_id=handler_user_id,
        assign_only=assign_only,
        handler_required=handler_required,
        request_codes=tuple(task.get("request_codes") or ()),
    )
    print(f"[审批] 工作台办理通过（UI）：{task.get('process_name', '')} "
          f"{task.get('task_name', '')} → {msg}")
    return msg
