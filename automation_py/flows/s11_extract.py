"""S11 线下论证规划（纯 UI）：规划页只落论证方式/起止时间/地点。

2026-12-09 市场调研一期改造后，线下论证不抽取专家：
- 保存规划后列表出现「修改线下规划」「完善线下论证」，不再有勾选专家/拨号登记；
- 名单与论证报告在 S13 的「完善线下论证」里录入（``offline.html``）。

幂等判据（列表按钮）：
- 已提交/已完成：只有「查看线下论证信息」，没有「完善线下论证」→ 跳过；
- 已规划未开始：有「修改线下规划」或「完善线下论证」→ 跳过规划；
- 未规划：有「规划抽取」（新行，事件同为 extract）。
"""
from __future__ import annotations

GATHER_PLACE = "自动化测试会议室"
# 论证开始时间提前量：S13 要等论证开始后才能上传结果。
# 2026-12-14 起线下论证改版后，论证开始后列表仍保留「完善线下论证」入口，失败重试可自愈
# （不再依赖「修改线下规划」），因此从 5 分钟收紧到 2 分钟，减少每条全链的空等。
GATHER_LEAD_MINUTES = 2


def s11_extract(session, ctx: dict) -> dict:
    """线下论证规划：填论证起止时间与地点，保存后由 S13 录名单/传报告。"""
    from pages.survey_argument import SurveyArgumentPage
    from pages.survey_extract import SurveyExtractPage

    name = ctx["project_name"]
    list_page = SurveyArgumentPage(session)
    list_page.search(name)
    state = list_page.state_of(name)
    extract_status = list_page.extract_status_of(name)

    submitted = (list_page.has_action(name, "查看线下论证信息")
                 and not list_page.has_action(name, "完善线下论证"))
    if state == "论证完成" or submitted:
        print(f"[S11] 线下论证已提交/完成（项目状态={state or '空'}），跳过规划")
        return ctx

    planned = any(list_page.has_action(name, text)
                  for text in ("修改线下规划", "完善线下论证"))
    if planned:
        print(f"[S11] 已有线下论证规划（项目状态={state}，抽取状态={extract_status}），跳过规划")
        return ctx

    if not list_page.has_action(name, "规划抽取"):
        raise AssertionError(
            "调研论证列表没有「规划抽取」入口，无法新建线下论证规划"
            f"（项目状态={state or '空'}，抽取状态={extract_status or '空'}）。"
            "通常是论证开始时间已过或规划已存在：请用「修改线下规划」/「完善线下论证」推进，"
            "或换一条新申请单。")

    page = SurveyExtractPage(list_page, session)
    frame = page.open_extract(name)
    start, end = page.fill_offline_plan(
        frame, gather_place=GATHER_PLACE, gather_minutes=GATHER_LEAD_MINUTES)
    ctx["gather_time"], ctx["gather_end_time"] = start, end
    page.save_offline_plan(frame)
    print(f"[S11] 线下论证规划已保存：论证 {start} ~ {end}，地点 {GATHER_PLACE}")
    return ctx
