"""S11 专家抽取（纯 UI）：规划抽取 → 勾选专家 → 手工拨号登记 → 列表“抽取状态=已抽名单”。

- 全程页面操作：条件从规划页候选中选（不调接口），勾选/登记在 pick.html / manualDial.html；
- 通知方式固定手工拨号：不走语音外呼、不需要 mock 电话回调；
- 本地栈默认隔离了 HP→professor 的抽取建项 MQ 通道，仍用本地 MQ 桥接脚本（基础设施，非业务接口）。
"""
from __future__ import annotations

from core import browser as browser_helpers
from core.assert_helper import assert_true
from flows.common import wait_until

EXPERT_COUNT = 3
GATHER_PLACE = "自动化测试会议室"
PICK_URL = "surveyArgument/pick.html"


def s11_extract(session, ctx: dict) -> dict:
    """规划抽取（线下/手动/手工拨号）→ 勾选 3 名专家 → 拨号登记 → 抽取状态=已抽名单。"""
    from pages.survey_argument import SurveyArgumentPage
    from pages.survey_extract import SurveyExtractPage

    is_local = bool(getattr(getattr(session, "cfg", None), "is_local", False))
    list_page = SurveyArgumentPage(session)
    list_page.search(ctx["project_name"])

    status = list_page.extract_status_of(ctx["project_name"])
    if "已抽名单" in status:
        print("[S11] 专家已抽取完成（列表抽取状态=已抽名单），跳过")
        return ctx

    planned = any(list_page.has_action(ctx["project_name"], text)
                  for text in ("勾选专家", "继续勾选", "拨号登记"))
    confirmed, total = list_page.progress_of(ctx["project_name"])
    page = SurveyExtractPage(list_page, session)

    # ── 1. 规划抽取（未规划时）──
    if planned:
        print(f"[S11] 已有抽取规划（抽取状态={status}，已确认 {confirmed}/{total}），跳过规划")
    else:
        frame = page.open_extract(ctx["project_name"])
        chosen = page.choose_condition(frame, min_count=EXPERT_COUNT)
        start, _ = page.fill_plan(
            frame, dial_mode="MANUAL", gather_place=GATHER_PLACE,
            expert_count=EXPERT_COUNT, condition_key=chosen["code"],
            condition_name=chosen["name"])
        ctx["gather_time"] = start
        ctx["argument_condition"] = chosen
        result = page.save_plan(frame)
        print(f"[S11] 规划已保存（UI）：线下论证 / 手动抽选 / 手工拨号 / 条件 {chosen['name']}（{result}）")

    # 本地环境：HP 定时任务被本地栈关闭，outbox relay 不执行，需要本地 MQ 桥接
    if is_local:
        try:
            from scripts.local_draw_bridge import publish_pending

            bridged = publish_pending()
            if bridged:
                print(f"[S11] 本地 MQ 桥接：已投递 {bridged} 条建项消息")
        except Exception as exc:  # noqa: BLE001 - 本地 docker 不可用时跳过
            print(f"[S11] 本地 MQ 桥接跳过：{exc}")

    # ── 2. 勾选专家（缺口 = 3 - 已确认人数）──
    need = max(0, EXPERT_COUNT - confirmed)
    expert_uuids: list[str] = []
    if need > 0:
        if not any(PICK_URL in (f.url or "") for f in session.page.frames):
            page.open_pick(ctx["project_name"])
        pick_frame = browser_helpers.get_frame(session.page, PICK_URL)
        expert_uuids = page.pick_experts(pick_frame, need)
        session.page.wait_for_timeout(1000)  # 等列表按弹窗 end 回调刷新
        print(f"[S11] 已勾选专家（UI 勾选页）：{expert_uuids}")
    else:
        print("[S11] 已确认人数已满，跳过勾选")

    # ── 3. 手工拨号登记 ──
    dial_frame = page.dial_frame_or_open(ctx["project_name"])
    registered = page.register_all_agree(dial_frame)
    page.close_dial(dial_frame)
    browser_helpers.close_all_layers(session.page)
    print(f"[S11] 已在拨号登记页登记 {registered} 位专家为参与")

    list_page.search(ctx["project_name"])
    wait_until(
        lambda: "已抽名单" in list_page.extract_status_of(ctx["project_name"]),
        timeout_s=45,
        message="拨号登记后列表抽取状态未变为“已抽名单”",
    )
    assert_true("已抽名单" in list_page.extract_status_of(ctx["project_name"]),
                "抽取完成判定失败")
    print("[S11] 抽取完成（列表抽取状态=已抽名单）OK")
    ctx["expert_uuids"] = expert_uuids
    return ctx
