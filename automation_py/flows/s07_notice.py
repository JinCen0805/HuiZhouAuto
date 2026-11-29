"""S07 调研公告编制与发布：套用模板 → 定时发布（开始时间已过=立即发布）→ 列表状态调研中（纯 UI）。"""
from __future__ import annotations

from core.assert_helper import assert_true
from flows import ui_state


def s07_notice(session, ctx: dict) -> dict:
    """编辑公告并发布，以列表“状态=调研中”为发布成功的页面信号。"""
    page = ui_state.survey_page(session)
    page.search(ctx["project_name"])
    assert_true(page.has_action(ctx["project_name"], "编辑公告"),
                "调研项目列表未出现“编辑公告”操作（S06 未完成？）")

    last_error = ""
    for attempt in range(1, 3):
        try:
            notice_frame = page.open_notice(ctx["project_name"])
            page.publish_by_dialog(notice_frame)
            # 定时发布由后端定时任务扫描生效（最长约 60s），页面状态变为调研中
            ui_state.wait_survey_state(
                session, ctx["project_name"], (ui_state.SV_SURVEYING,),
                timeout_s=100, src=f"S07 公告发布后（第 {attempt} 次）")
            print("[S07] 调研公告已发布，列表状态=调研中 OK")
            ctx["survey_published"] = True
            return ctx
        except Exception as exc:  # noqa: BLE001 - 重开公告再发布一次
            last_error = str(exc)
            print(f"[S07] 第 {attempt} 次发布未生效，重试：{last_error[:120]}")
            page.search(ctx["project_name"])
    raise AssertionError(f"调研公告发布后未进入调研中：{last_error[:300]}")
