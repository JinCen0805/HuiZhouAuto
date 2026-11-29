"""S16 采购文件审计（纯 UI）：HP 编辑送审报告 → 推送主任复核 → 主任复核 → 推送审计；
纪检 审理（OnlyOffice 报告保存）→ 提交主任审批 → 主任办理通过。

所有状态判定读页面列表文案：
- HP 审计管理（承办干事视角）：待推送 / 主任复核中 / 主任复核通过，待推送 / 审计中 / 已通过 / 被退回 / 已驳回；
- HP 审计管理（主任视角）：待复核 / 已推送 / 已通过 / 被退回；
- 纪检 采购专项审计：待审理 / 待主任审批 / 已通过 / 已退回 / 主任驳回待修改。
"""
from __future__ import annotations

from flows import ui_state


def _hp_audit_status(session, project_name: str) -> str:
    from pages.audit_management import AuditManagementPage

    return AuditManagementPage(session).status_of(project_name)


def _jjjc_audit_status(session, project_name: str) -> str:
    from pages.jjjc_purchase_audit import JjjcPurchaseAuditPage

    return JjjcPurchaseAuditPage(session).status_of(project_name)


def s16_audit(hp_session, auditor_session, audit_director_session,
              dept_director_session, ctx: dict) -> dict:
    """完成审计推送、报告保存、审理与主任审批。"""
    # 仅本地环境需要同步审计账号在纪检平台的登录 key（DB9→DB7）
    is_local = bool(getattr(getattr(hp_session, "cfg", None), "is_local", False))
    if is_local:
        try:
            from scripts.local_env import sync_redis_keys

            synced = sync_redis_keys(["sjyj", "sjbzr"])
            if synced:
                print(f"[S16] 本地 Redis key 同步：{synced}")
        except Exception as exc:  # noqa: BLE001 - 本地 docker 不可用时跳过
            print(f"[S16] Redis key 同步跳过：{exc}")

    request_status = ui_state.request_status(hp_session, ctx["project_name"])
    if request_status in (ui_state.REQ_WAIT_REVIEW, ui_state.REQ_REVIEWING,
                          ui_state.REQ_WAIT_METHOD, ui_state.REQ_WAIT_EXECUTION,
                          ui_state.REQ_PURCHASING):
        print(f"[S16] 申请单状态 {request_status}，审计已完成，跳过")
        ctx["audit_passed"] = True
        return ctx

    _ui_audit_flow(hp_session, auditor_session, audit_director_session, dept_director_session, ctx)
    final_text = ui_state.wait_request_status(
        hp_session, ctx["project_name"],
        (ui_state.REQ_WAIT_REVIEW, ui_state.REQ_REVIEWING, ui_state.REQ_WAIT_METHOD),
        timeout_s=40, src="S16 审计通过后")
    print(f"[S16] 申请单状态={final_text}（待审查与方式分配）OK")
    ctx["audit_passed"] = True
    return ctx


def _ui_audit_flow(hp_session, auditor_session, audit_director_session,
                   dept_director_session, ctx: dict) -> None:
    from pages.audit_management import AuditManagementPage
    from pages.jjjc_purchase_audit import JjjcPurchaseAuditPage

    name = ctx["project_name"]

    # ── HP 侧：报告 + 推送主任复核（承办干事视角）──
    handler_status = _hp_audit_status(hp_session, name)
    need_report = any(key in handler_status for key in ("待推送", "被退回", "已驳回")) \
        and "复核" not in handler_status
    if need_report:
        AuditManagementPage(hp_session).write_report_and_save(name)
        print("[S16] 审计报告已保存（OnlyOffice 在线编辑器，UI）")
        state = AuditManagementPage(hp_session).submit_to_director(name)
        print(f"[S16] 已推送主任复核（UI），列表状态：{state}")
    else:
        print(f"[S16] 当前审计状态 {handler_status!r}，跳过报告编辑与推送复核")

    # ── HP 侧：主任复核（主任视角 待复核）──
    director_status = _hp_audit_status(dept_director_session, name)
    if "待复核" in director_status:
        state = AuditManagementPage(dept_director_session).review_pass(name)
        print(f"[S16] 承办部门主任复核通过（UI），列表状态：{state}")
    else:
        print(f"[S16] 主任视角状态 {director_status!r}，跳过复核")

    # ── HP 侧：推送审计（主任视角 主任复核通过，待推送）──
    director_status = _hp_audit_status(dept_director_session, name)
    if "复核通过" in director_status or director_status.strip() == "待推送":
        state = AuditManagementPage(dept_director_session).push_audit(
            name, auditor_keyword="审计员甲")
        print(f"[S16] 已推送审计（UI），列表状态：{state}")
    else:
        print(f"[S16] 主任视角状态 {director_status!r}，跳过推送审计")

    # ── 纪检侧：审理 + 提交主任审批 ──
    jjjc_status = _jjjc_audit_status(auditor_session, name)
    if "已通过" in jjjc_status:
        print(f"[S16] 纪检审计已通过（{jjjc_status}），跳过")
        return
    if "待审理" in jjjc_status or "驳回" in jjjc_status or "退回" in jjjc_status:
        state = JjjcPurchaseAuditPage(auditor_session).review(
            name, "自动化测试审计意见：同意")
        print(f"[S16] 审计员审理完成（UI），纪检列表状态：{state}")
    else:
        print(f"[S16] 纪检列表状态 {jjjc_status!r}，跳过审理")

    director_jjjc = _jjjc_audit_status(audit_director_session, name)
    if "待主任审批" in director_jjjc:
        state = JjjcPurchaseAuditPage(audit_director_session).pass_director(name)
        print(f"[S16] 审计部主任通过（UI），纪检列表状态：{state}")
    else:
        print(f"[S16] 纪检主任视角状态 {director_jjjc!r}，跳过主任审批")
