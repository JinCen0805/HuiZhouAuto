"""S13 线下论证（纯 UI）：手填线下人员名单（行内标记组长）→ 上传论证报告 → 提交完成。

2026-12-09 起线下论证不再「指定组长 + result.html 上传结果」：
- 组长在「完善线下论证」（``offline.html``）的人员名单里用行内 radio 标记，名单与报告提交后一起锁定；
- 论证开始后页面才开放上传区与【提交并完成论证】（后端 canUploadOfflineResult 闸门）；
- 提交成功后调研项目状态=论证完成(6)，采购申请进入「待编制采购需求文件」。
"""
from __future__ import annotations

import time
from datetime import datetime

from core.assert_helper import assert_true
from core.upload_names import ARGUMENT_REPORT_NAME, SOURCE_PDF, named_copy
from flows import ui_state
from pages.survey_argument import SurveyArgumentPage

# 线下人员名单：姓名/部门/电话都必填；第 1 人标记组长
ROSTER = [
    ("张全科", "医务部", "13800138001"),
    ("李安全", "医务部", "13800138002"),
    ("王技术", "医务部", "13800138003"),
]


def _wait_argument_start(ctx: dict, timeout_s: int = 420) -> None:
    gather_time = ctx.get("gather_time")
    if not gather_time:
        return
    gather_dt = datetime.strptime(str(gather_time)[:19], "%Y-%m-%d %H:%M:%S")
    deadline = time.time() + timeout_s
    while datetime.now() < gather_dt:
        if time.time() > deadline:
            raise TimeoutError(f"等待论证开始超时（gatherTime={gather_time}）")
        remain = (gather_dt - datetime.now()).total_seconds()
        print(f"[S13] 等待论证开始：还剩 {remain:.0f}s")
        time.sleep(min(10, max(1, remain + 1)))


def s13_argument(session, ctx: dict) -> dict:
    """录线下名单（含组长）→ 等论证开始 → 上传论证报告 → 提交并完成论证。"""
    assert_true(SOURCE_PDF.exists(), f"论证报告文件不存在：{SOURCE_PDF}")
    result_file = named_copy(ARGUMENT_REPORT_NAME)
    from core import browser as browser_helpers

    name = ctx["project_name"]
    browser_helpers.close_all_layers(session.page)
    page = SurveyArgumentPage(session)
    page.search(name)

    state = ui_state.survey_state(session, name)
    if state == ui_state.SV_ARGUMENT_DONE:
        print(f"[S13] 论证已完成（项目状态={state}），跳过")
        ctx["argument_done"] = True
        return ctx

    # 1) 线下人员名单（论证开始前也可录；名单提交后锁定）
    if page.has_action(name, "完善线下论证"):
        frame = page.open_offline_info(name)
        rows = page.fill_offline_roster(frame, ROSTER)
        message = page.save_offline_roster(frame)
        print(f"[S13] 线下人员名单已保存：{rows} 人（第 1 人标记组长），提示={message}")
        frame.locator("#cancelBtn").click()
        deadline = time.time() + 15
        while time.time() < deadline and any(
                "surveyArgument/offline.html" in f.url for f in session.page.frames):
            session.page.wait_for_timeout(300)
    else:
        print("[S13] 列表无「完善线下论证」入口（可能已提交），跳过名单录入")

    # 2) 等论证开始（上传闸门）
    _wait_argument_start(ctx)

    # 3) 上传论证报告并提交
    page.search(name)
    if page.has_action(name, "完善线下论证"):
        frame = page.open_offline_info(name)
        page.wait_upload_ready(frame, timeout_s=90)
        page.upload_offline_result(frame, str(result_file))
        message = page.submit_offline_result(frame)
        print(f"[S13] 线下论证结果已提交：{message}")
    elif page.has_action(name, "查看线下论证信息"):
        print("[S13] 列表已是「查看线下论证信息」（可能已提交），跳过提交")
    else:
        raise AssertionError(
            f"调研论证列表既无「完善线下论证」也无「查看线下论证信息」；行文本="
            f"{page.find_row(name).inner_text()[:300]}")

    project_state = ui_state.wait_survey_state(
        session, name, (ui_state.SV_ARGUMENT_DONE,),
        timeout_s=60, src="S13 提交论证结果后")
    print(f"[S13] 论证完成，列表状态={project_state} OK")

    ui_state.wait_request_status(
        session, name, (ui_state.REQ_WAIT_REQUIREMENT,),
        timeout_s=40, src="S13 论证完成后")
    print(f"[S13] 申请单状态={ui_state.REQ_WAIT_REQUIREMENT}（待编制采购需求）OK")
    ctx["argument_done"] = True
    return ctx
