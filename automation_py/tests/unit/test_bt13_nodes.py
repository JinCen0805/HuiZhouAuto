"""BT13 节点表：2026-12-08 起线上是 6 节点，且“选采购办干事”的位置随采购类别切换。"""
from __future__ import annotations

from flows import s20_execution


def _sessions() -> dict:
    return {key: object() for key in
            ("director", "dept_leader", "procurement_director", "vice_leader", "vice_president")}


def test_bt13_nodes_follow_online_six_node_flow():
    nodes = s20_execution._bt13_nodes(_sessions())
    assert [n["task"] for n in nodes] == [
        "承办部门主任审批",
        "承办部门分管院领导审批",
        "采购办主任审批",
        "分管领导审批",
        "分管院领导审批",
        "采购办主任指定采购办干事",
    ]
    assert [n["mode"] for n in nodes] == ["approve"] * 5 + ["assign_handler"]
    # 选人只在「采购办主任审批」（紧急短链，可选）和末节点（普通/紧急≥3万，必选）出现
    assert [n["handler"] for n in nodes] == ["none", "none", "optional", "none", "none", "required"]
    assert nodes[2]["session"] is nodes[5]["session"], "两个选人节点都是采购办主任账号"


def test_bt13_node_keys_unique_for_resume_tracking():
    keys = [n["key"] for n in s20_execution._bt13_nodes(_sessions())]
    assert len(keys) == len(set(keys)), "ctx['bt13_done'] 按 key 记录，重复会让节点被误跳过"
