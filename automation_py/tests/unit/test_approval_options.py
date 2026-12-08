"""审批弹窗：下拉选人（按关键字）+ 待办行定位（任务名精确优先）。"""
from __future__ import annotations

from pages.approval_workbench import ApprovalWorkbenchPage

pick = ApprovalWorkbenchPage.pick_option_index
match = ApprovalWorkbenchPage.match_todo_row


def test_prefers_without_numeric_suffix():
    texts = ["采购办经办人1", "采购办经办人", "采购办经办人2"]
    assert pick(texts, "采购办经办人") == 1


def test_falls_back_to_contains():
    texts = ["cy-cgb-jbr1（采购办经办人1）", "cy-cgb-jbr（采购办经办人）"]
    assert pick(texts, "采购办经办人") == 1


def test_only_numeric_suffix_still_matches():
    texts = ["采购办经办人1（张三）", "其他岗位"]
    assert pick(texts, "采购办经办人") == 0


def test_no_match_returns_minus_one():
    assert pick(["财务部", "审计部"], "采购办经办人") == -1


def test_empty_keyword_takes_first():
    assert pick(["甲", "乙"], "") == 0
    assert pick([], "") == -1


def _row(index: int, task: str, request_code: str = "FW-YWB-CG20260139",
         process: str = "BT13采购执行申请审批") -> dict:
    return {"index": str(index), "taskName": task, "requestCode": request_code,
            "processName": process}


def test_match_prefers_exact_task_name_over_contains():
    """「分管院领导审批」不能先命中「承办部门分管院领导审批」。"""
    rows = [_row(1, "承办部门分管院领导审批"), _row(5, "分管院领导审批")]
    hit = match(rows, process_name="BT13", task_name="分管院领导审批")
    assert hit is not None and hit["index"] == "5"


def test_match_falls_back_to_contains():
    rows = [_row(3, "采购办主任审批")]
    hit = match(rows, process_name="BT13", task_name="采购办主任")
    assert hit is not None and hit["index"] == "3"


def test_match_filters_by_request_code_and_process():
    rows = [_row(0, "承办部门主任审批", request_code="FW-YWB-CG20260001"),
            _row(1, "承办部门主任审批", request_code="FW-YWB-CG20260139"),
            _row(2, "承办部门主任审批", request_code="FW-YWB-CG20260139", process="BT14编制文件审批")]
    hit = match(rows, request_code="FW-YWB-CG20260139", process_name="BT13",
                task_name="承办部门主任审批")
    assert hit is not None and hit["index"] == "1"
    assert match(rows, request_code="FW-YWB-CG20269999") is None
    assert match([], task_name="任意") is None


def test_match_never_crosses_requests():
    """续跑时绝不能把别人单据的同名待办当成自己的（线上踩过）。"""
    rows = [_row(0, "承办部门主任审批", request_code="HW-YWB-CG20260092")]
    assert match(rows, request_code="FW-YWB-CG20260139", task_name="承办部门主任审批") is None


def test_match_accepts_execution_project_code_as_alt():
    """BT13 待办行的编号可能退化为执行项目号 EP-…。"""
    rows = [_row(0, "采购办主任审批", request_code="EP-20261211")]
    hit = match(rows, request_code="FW-YWB-CG20260139",
                request_codes=("EP-20261211",), task_name="采购办主任审批")
    assert hit is not None and hit["index"] == "0"
