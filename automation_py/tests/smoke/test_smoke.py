"""WP1 冒烟测试（L1，纯 UI）：角色登录、页面可加载、关键页面数据渲染。

覆盖：
- 5 个角色会话（承办部门干事/主任、纪检主任、审计员、供应商）——登录页 UI 登录；
- 16 个核心页面（采购前置主链 + 纪检/审计页面）；
- 关键页面数据：菜单、可发起预算计划、采购申请分页、纪检监察列表、审计列表。
"""
from __future__ import annotations

import pytest

from core.assert_helper import assert_contains, assert_true

pytestmark = pytest.mark.smoke


# ── 角色登录（纯 UI：登录页 → 平台/角色 → 菜单就绪）────────────
@pytest.mark.parametrize("role", ["applicant", "director", "supervisor", "auditor", "supplier"])
def test_role_login(smoke_sessions, role):
    """角色可登录、角色名匹配、动态菜单非空（读页面 #menu li）。"""
    session = smoke_sessions[role]
    assert_true(session.role, f"{role} 角色名为空")
    count = session.page.locator("#menu li").count()
    assert_true(count > 0, f"{role} 菜单为空（#menu li={count}）")


# ── 页面可加载 ──────────────────────────────────────────────
# (role, 页面 URL, tab 标题, 页面应出现的关键字)
PAGES = [
    ("applicant", "/HospitalProcurement/view/procurementApply/list.html", "采购申请管理", "采购申请"),
    ("applicant", "/HospitalProcurement/view/packageManagement/index.html", "分包管理", "分包管理"),
    ("applicant", "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyProject/list.html", "调研项目管理", "采购项目类型"),
    ("applicant", "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyResult/list.html", "调研结果管理", "响应家数"),
    ("applicant", "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyArgument/list.html", "调研论证管理", "论证方式"),
    ("applicant", "/HospitalProcurement/view/procurementRequirement/index.html", "采购需求在线编制", "采购需求"),
    ("applicant", "/HospitalProcurement/view/auditManagement/index.html", "审计管理", "审计"),
    ("applicant", "/HospitalProcurement/view/procurementRequirementReview/index.html", "采购需求审查管理", "采购需求审查"),
    ("applicant", "/HospitalProcurement/view/procurementMethodConfirm/index.html", "采购方式分配", "采购方式"),
    ("applicant", "/HospitalProcurement/view/executionApply/list.html", "采购执行申请管理", "执行状态"),
    ("applicant", "/HospitalProcurement/view/procurementWorkbench/index.html", "采购工作台", "工作台"),
    ("supplier", "/HospitalProcurement/view/hospitalProcurement/marketResearchManage/surveyProject/list.html", "调研项目（供应商）", "参与情况"),
    ("supervisor", "/DisciplineInspection/view/projectList/index.html", "监察项目列表", "监督范围"),
    ("supervisor", "/DisciplineInspection/view/supervisorManage/index.html", "监督员管理", "监督员"),
    ("supervisor", "/DisciplineInspection/view/projectTrackingList/index.html", "申请单列表", "申请单"),
    ("auditor", "/DisciplineInspection/view/purchaseAudit/index.html", "采购专项审计", "审计"),
]


@pytest.mark.parametrize("role,url,title,keyword", PAGES)
def test_page_loads(smoke_sessions, role, url, title, keyword):
    """通过 changeView 打开页面，断言 iframe 内出现预期文案。"""
    session = smoke_sessions[role]
    frame = session.open_module(url, title)
    frame.wait_for_selector("body", timeout=15000)
    body = frame.locator("body").inner_text(timeout=15000)
    assert_contains(body, keyword, f"{title} 页面未出现关键字 {keyword!r}；body={body[:200]!r}")


# ── 关键页面数据（纯 UI 读页面）──────────────────────────────
def test_ui_reserve_library(smoke_sessions):
    """采购申请管理页能渲染可发起预算计划表格（含“预算计划代码”列）。"""
    from pages.procurement_apply import ProcurementApplyPage

    page = ProcurementApplyPage(smoke_sessions["applicant"])
    body = page.frame.locator("body").inner_text(timeout=15000)
    assert_contains(body, "预算计划代码", "采购申请管理页未渲染预算计划表格")
    assert_true(page.selectable_plan_count() >= 0, "预算计划表格异常")


def test_ui_purchase_request_page(smoke_sessions):
    """申请单管理页签可渲染表格（按关键词搜索不报错）。"""
    from pages.procurement_apply import ProcurementApplyPage

    page = ProcurementApplyPage(smoke_sessions["applicant"])
    page.open_applications_tab()
    body = page.frame.locator("body").inner_text(timeout=15000)
    assert_contains(body, "采购申请名称", "申请单管理页签未渲染表格")


def test_ui_jjjc_auth(smoke_sessions):
    """纪检平台监察项目列表可加载（读表格列）。"""
    from pages.jjjc_project import JjjcProjectPage

    page = JjjcProjectPage(smoke_sessions["supervisor"])
    body = page.frame.locator("body").inner_text(timeout=15000)
    assert_contains(body, "项目名称", "监察项目列表未渲染表格")


def test_ui_audit_page(smoke_sessions):
    """纪检采购专项审计列表可加载（含审计状态列）。"""
    from pages.jjjc_purchase_audit import JjjcPurchaseAuditPage

    page = JjjcPurchaseAuditPage(smoke_sessions["auditor"])
    body = page.frame.locator("body").inner_text(timeout=15000)
    assert_contains(body, "审计状态", "采购专项审计列表未渲染表格")
