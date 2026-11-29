"""审批弹窗下拉选人：按关键字选，避免选中数字后缀的近似项。"""
from __future__ import annotations

from pages.approval_workbench import ApprovalWorkbenchPage

pick = ApprovalWorkbenchPage.pick_option_index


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
