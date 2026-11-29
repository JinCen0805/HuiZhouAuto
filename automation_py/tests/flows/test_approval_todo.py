"""审批工作台待办只读校验（纯 UI）：待办列表可查、关键列有值。"""
from __future__ import annotations

import pytest

from pages.approval_workbench import ApprovalWorkbenchPage

pytestmark = pytest.mark.p1


def test_approval_todo_readonly(flow_sessions):
    """待办列表可渲染、行字段完整（不产生任何写操作）。"""
    page = ApprovalWorkbenchPage(flow_sessions["director"])
    rows = page.todo_rows()
    assert isinstance(rows, list), f"待办行类型异常：{type(rows)}"
    print(f"\n[审批] 待办数量={len(rows)}")
    for row in rows[:3]:
        print(f"  - {row.get('taskName')} | {row.get('processName')} | {row.get('requestCode')}")
    if rows:
        first = rows[0]
        assert first.get("processName") or first.get("taskName"), f"待办行缺少流程/任务名：{first}"
