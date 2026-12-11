"""纯 UI 状态读取：从各模块列表页读状态文案，替代接口断言。

约定：自动化主链不再直调接口（`BrowserSession.api()` 会抛错），所有“等状态变化/断言状态”
都通过页面文案完成。本模块按模块缓存页面对象（模块切换会销毁 iframe，失效时自动重开）。
"""
from __future__ import annotations

from flows.common import wait_until

# 采购申请状态文案（procurementApply/list.html STATUS_LABELS）
REQ_DRAFT = "草稿"
REQ_WAIT_SUPERVISOR = "待分配监督员"
REQ_WAIT_PACKAGE = "待分包"
REQ_SURVEYING = "待调研"
REQ_PURCHASING = "采购中"
REQ_WAIT_METHOD = "待分配采购方式"
REQ_WAIT_EXECUTION = "待发起采购执行"
REQ_WAIT_REQUIREMENT = "待编制采购需求文件"
REQ_REQUIREMENT_APPROVING = "编制文件审批中"
REQ_WAIT_AUDIT = "待审计"
REQ_REVIEWING = "采购需求审查中"
REQ_WAIT_REVIEW = "待审查与方式分配"

# 调研项目状态文案（surveyProject/list.js stateText）
SV_SURVEYING = "调研中"
SV_WAIT_NOTICE = "待发布调研公告"
SV_WAIT_NOTICE_AUDIT = "待主任审核内容"
SV_WAIT_INFO = "待完善论证信息"
SV_WAIT_ARGUMENT = "待论证"
SV_ARGUING = "论证中"
SV_ARGUMENT_DONE = "论证完成"
SV_WAIT_DIRECTOR = "待部门主任审批"
SV_WAIT_HANDLER = "待部门干事审批"

_APPLY_PAGES: dict[int, object] = {}
_SURVEY_PAGES: dict[int, object] = {}


def _frame_alive(session, page_obj, url_part: str) -> bool:
    """模块缓存可用性：frame 未销毁，且对应模块 iframe 当前可见。

    HP 壳的 changeView 会保留其它模块的 iframe（display:none），因此只看 is_detached 不够，
    否则会在隐藏的旧模块里等表格“可见”而超时。
    """
    try:
        frame = page_obj.frame
        if frame is None or frame.is_detached():
            return False
    except Exception:  # noqa: BLE001
        return False
    try:
        return bool(session.page.evaluate(
            """(u) => Array.from(document.querySelectorAll('iframe'))
                .some(f => (f.src || '').includes(u) && f.offsetParent !== null)""", url_part))
    except Exception:  # noqa: BLE001
        return False


APPLY_URL = "procurementApply/list.html"
SURVEY_URL = "surveyProject/list.html"


def register_apply_page(session, page) -> None:
    """把流程里已创建的采购申请页交给本模块复用，避免重复打开菜单。"""
    _APPLY_PAGES[id(session)] = page


def apply_page(session):
    """复用同一会话的采购申请管理页（模块被切走/隐藏时自动重新打开）。"""
    from pages.procurement_apply import ProcurementApplyPage

    page = _APPLY_PAGES.get(id(session))
    if page is None or not _frame_alive(session, page, APPLY_URL):
        page = ProcurementApplyPage(session)
        _APPLY_PAGES[id(session)] = page
    return page


def survey_page(session):
    """调研项目管理列表页（按会话缓存，模块被切走/隐藏时自动重新打开）。"""
    from pages.survey_project import SurveyProjectPage

    page = _SURVEY_PAGES.get(id(session))
    if page is None or not _frame_alive(session, page, SURVEY_URL):
        page = SurveyProjectPage(session)
        _SURVEY_PAGES[id(session)] = page
    return page


def request_status(session, request_name: str) -> str:
    """读采购申请管理列表的状态文案（按名称搜索）。"""
    page = apply_page(session)
    page.search_applications(request_name)
    return page.application_status(request_name)


def wait_request_status(session, request_name: str, expected: tuple[str, ...],
                        timeout_s: int = 60, src: str = "") -> str:
    return wait_until(
        lambda: (lambda s: s if s in expected else None)(request_status(session, request_name)),
        timeout_s=timeout_s,
        message=f"采购申请状态未进入 {expected}（{src or request_name}）",
        describe=lambda: request_status(session, request_name),
    )


def find_request(session, request_code: str = "", name_prefix: str = "") -> dict | None:
    """按申请编号或名称前缀找一条申请（续跑定位）。"""
    page = apply_page(session)
    page.search_applications(name=name_prefix, code=request_code)
    rows = page.application_rows()
    if not rows:
        return None
    if request_code:
        for row in rows:
            if row.get("requestCode") == request_code:
                return row
        return None
    return rows[0]


def request_code_of(session, request_name: str) -> str:
    page = apply_page(session)
    page.search_applications(request_name)
    return page.request_code_of(request_name)


def survey_state(session, project_name: str) -> str:
    page = survey_page(session)
    page.search(project_name)
    return page.state_of(project_name)


def wait_survey_state(session, project_name: str, expected: tuple[str, ...],
                      timeout_s: int = 90, src: str = "") -> str:
    return wait_until(
        lambda: (lambda s: s if s in expected else None)(survey_state(session, project_name)),
        timeout_s=timeout_s,
        message=f"调研项目状态未进入 {expected}（{src or project_name}）",
        describe=lambda: survey_state(session, project_name),
    )


def find_any_request(session, name_prefix: str = "UI自动化-") -> dict | None:
    """按名称前缀找最新一条申请（列表默认按创建时间倒序），用于 --resume。"""
    page = apply_page(session)
    page.search_applications(name_prefix)
    rows = page.application_rows()
    if not rows:
        return None
    row = rows[0]
    return {"requestCode": row.get("requestCode", ""), "requestName": row.get("requestName", "")}


def clear_cache() -> None:
    _APPLY_PAGES.clear()
    _SURVEY_PAGES.clear()
