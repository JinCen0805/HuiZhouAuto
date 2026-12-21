"""S01 采购申请发起（计划内）：选预算计划 → 保存草稿 → 确认。纯 UI。"""
from __future__ import annotations

import re

from core.assert_helper import assert_true
from flows import ui_state
from pages.procurement_apply import ProcurementApplyPage


def _pick_group(page, plan_count: int, blocked: set[str], strict: bool = True) -> list[dict] | None:
    """从当前页开始向后翻，找到够数的组就**在那一页**返回计划（不回翻，避免 re-render 后定位不到）。

    strict：只接受后端会放行的计划（已生效 + 审批通过 + 未引用 + 未过期）。
    """
    page_no = 1
    while True:
        for group in page.selectable_plan_groups():
            usable = [row for row in group
                      if str(row.get("uuid") or "") not in blocked
                      and str(row.get("gov") or "") != "是"
                      and (not strict or row.get("eligible"))]
            if len(usable) >= plan_count:
                print(f"[S01] 第 {page_no} 页选中 {len(usable[:plan_count])} 个预算计划"
                      f"（{'已生效' if strict else '含未生效/审批未通过'}）")
                return usable[:plan_count]
        if not page.next_page():
            return None
        page_no += 1


def _rejected_reserve_uuid(text: str) -> str:
    """从「储备项目不可引用或已被占用：<uuid>」里取出 uuid（32 位十六进制）。"""
    match = re.search(r"[0-9a-f]{32}", text or "", re.IGNORECASE)
    return match.group().lower() if match else ""


def s01_apply(session, ctx: dict) -> dict:
    """执行采购申请发起，写入 ctx：request_code / plan_text。"""
    page = ProcurementApplyPage(session)

    # 同名申请防重：申请单管理按名称搜索，已存在（含草稿）直接报错，避免重复建单
    page.search_applications(ctx["project_name"])
    if page.has_application(ctx["project_name"]):
        raise AssertionError(
            f"同名采购申请已存在：{ctx['project_name']!r}，请换名字或用 --resume --request-code 续跑")
    page.open_launch_tab()

    assert_true(page.selectable_plan_count() > 0, "没有可发起的预算计划（非本部门/已引用？）")
    plan_count = int(ctx.get("plan_count") or 1)
    if plan_count > 1:
        if ctx.get("plan_keyword"):
            page.search_plans(ctx["plan_keyword"])
        blocked: set[str] = set()   # 后端拒绝过的预算计划（不可引用/已被占用/未到有效期）
        saved = False
        plan_keyword = ctx.get("plan_keyword") or ""
        for attempt in range(1, 7):
            page.open_launch_tab()
            page.search_plans(plan_keyword)   # 重新查询，回到第 1 页
            page.clear_plan_selection()
            plans = _pick_group(page, plan_count, blocked, strict=True)
            if plans is None:
                page.search_plans(plan_keyword)
                plans = _pick_group(page, plan_count, blocked, strict=False)
                if plans is not None:
                    print("[S01] 没有“已生效且审批通过”的干净组，退回任意可组合组（失败再排除重试）")
            assert_true(plans is not None,
                        f"没有 {plan_count} 个可组合的预算计划（已翻页查找，已排除 {len(blocked)} 个"
                        f"被后端拒绝的计划）：{ctx['project_name']}")
            ctx["plan_text"] = "、".join(p.get("text", "")[:40] for p in plans)
            edit_frame = page.combine_launch(plans)
            page.fill_draft(edit_frame, {
                "project_name": ctx["project_name"],
                "purchase_content": "自动化测试采购内容：用于验证采购前置流程自动化的物资采购。",
                "application_reason": "自动化测试申请理由：科室业务需要，申请采购。",
                "project_attribute": "1",
            })
            if page.save_draft():
                saved = True
                break
            if _draft_exists(page, ctx["project_name"]):
                saved = True
                page._close_all_layers()
                print("[S01] 草稿已落库（编辑弹窗未自动关闭，已按草稿确认）")
                break
            rejected = _rejected_reserve_uuid(page.last_error_text)
            if not rejected or rejected in blocked or attempt >= 6:
                break
            blocked.add(rejected)
            print(f"[S01] 预算计划被后端拒绝（{page.last_error_text[:60]!r}），排除该计划换一组重试：{rejected}")
            page._close_all_layers()
        assert_true(saved, f"组合发起（{plan_count} 个预算计划）保存草稿失败：{ctx['plan_text']}")
        print(f"[S01] 组合发起 {plan_count} 个预算计划：{ctx['plan_text'][:200]}")
    else:
        tried: set[str] = set()
        blocked: set[str] = set()   # 后端拒绝过的计划（uuid 或行文本）
        saved = False
        pages_seen = 0
        plan_keyword = ctx.get("plan_keyword") or ""
        for _attempt in range(10):
            if plan_keyword:
                # 单条发起也支持 --plan-keyword（此前只有多计划分支过滤）：用于指定某类计划，
                # 例如 12-21 用「种子」避开 category_code 超长的 2027 计划（见问题台账 §9）。
                page.search_plans(plan_keyword)
            entries = page.selectable_plan_entries()
            pool = [e for e in entries
                    if e["text"] not in tried and (e.get("uuid") or e["text"]) not in blocked
                    and str(e.get("gov") or "") != "是"]
            # 优先选后端会放行的计划（已生效/审批通过/未引用），没有才退回普通候选
            candidate = next((e for e in pool if e.get("eligible", True)), None) \
                or (pool[0] if pool else None)
            if candidate is None:
                # 本页可发起计划都试过了：翻页继续（本地反复跑会把第一页计划消耗完）
                pages_seen += 1
                if pages_seen > 5 or not page.next_page():
                    break
                page.page.wait_for_timeout(1200)
                tried.clear()
                continue
            tried.add(candidate["text"])
            ctx["plan_text"] = candidate["text"]
            try:
                edit_frame = page.click_single_launch(candidate["index"])
            except Exception as exc:  # noqa: BLE001 - 列表刷新导致索引失效时跳过
                print(f"[S01] 打开计划失败，跳过：{str(exc)[:80]}")
                page.page.wait_for_timeout(800)
                continue
            page.fill_draft(edit_frame, {
                "project_name": ctx["project_name"],
                "purchase_content": "自动化测试采购内容：用于验证采购前置流程自动化的物资采购。",
                "application_reason": "自动化测试申请理由：科室业务需要，申请采购。",
            })
            if page.save_draft():
                saved = True
                print(f"[S01] 选中预算计划：{ctx['plan_text'][:120]}")
                break
            if _draft_exists(page, ctx["project_name"]):
                saved = True
                page._close_all_layers()
                print(f"[S01] 草稿已落库（编辑弹窗未自动关闭）：{ctx['plan_text'][:80]}")
                break
            blocked.add(candidate.get("uuid") or candidate["text"])
            page.open_launch_tab()
            print(f"[S01] 该预算计划不可用（{page.last_error_text[:50] or '打开失败'}），"
                  f"尝试下一条：{ctx['plan_text'][:80]}")
        assert_true(saved, f"可发起预算计划均保存草稿失败（已尝试 {len(tried)} 条，"
                           f"排除 {len(blocked)} 条后端拒绝的计划）")
    print(f"[S01] 草稿已保存：{ctx['project_name']}")

    page.open_applications_tab()
    ctx["request_code"] = page.request_code_of(ctx["project_name"])
    print(f"[S01] 申请单号：{ctx['request_code']}")

    page.confirm_application(ctx["project_name"])
    ui_state.register_apply_page(session, page)
    # 线上 2026-12 起：确认（或计划外 BT8 通过）后直接进「待分包」，纪检分配监督员改为并行、
    # 不再阻塞主流程，因此不再经过「待分配监督员」（该状态仅留给在途数据纠正）；
    # 旧栈（本地参考栈）仍会返回「待分配监督员」，两种都算采购发起完成，具体由 S04 幂等处理。
    status = ui_state.wait_request_status(
        session, ctx["project_name"],
        (ui_state.REQ_WAIT_PACKAGE, ui_state.REQ_WAIT_SUPERVISOR),
        timeout_s=40, src="S01 确认后")
    print(f"[S01] 状态={status} OK（监督员由 S04 并行分配）")
    return ctx


def _draft_exists(page, project_name: str) -> bool:
    """保存草稿后弹窗未关时：到申请单管理按名称确认草稿已落库（纯 UI 判定）。"""
    try:
        page.search_applications(project_name)
        row = next((r for r in page.application_rows() if r.get("requestName") == project_name), None)
        return bool(row and row.get("status") == "草稿")
    except Exception:  # noqa: BLE001 - 判定失败按未保存处理
        return False
