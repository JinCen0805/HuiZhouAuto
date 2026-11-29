"""S04 纪检主任分配监督员：监察项目列表行【分配监督员】（纯 UI）→ 断言列表状态监察中。"""
from __future__ import annotations

from core import browser as browser_helpers


def s04_supervisor(session, ctx: dict) -> dict:
    """执行纪检分配监督员。分配后申请单状态 8 待分包 由 S05 从分包页验证。"""
    from pages.jjjc_project import JjjcProjectPage

    page = JjjcProjectPage(session)
    page.search(ctx["project_name"])
    page.find_row(ctx["project_name"])  # 等纪检侧出现该项目（S01 确认后同步生成）
    status = page.assign_supervisor(ctx["project_name"])
    print(f"[S04] 已在监察项目列表分配监督员（UI），列表状态：{status}")
    browser_helpers.close_all_layers(session.page)
    return ctx
