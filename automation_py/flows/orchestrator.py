"""全链编排：按步骤顺序执行 P0→status=9，支持断点续跑、失败重试与运行报告。

步骤函数统一为 `run(ctx) -> ctx`，由 `build_steps(sessions)` 按账号组装。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from core.reporter import Reporter, new_run_id
from flows import ui_state
from flows.s01_apply import s01_apply
from flows.s04_supervisor import s04_supervisor
from flows.s05_package import s05_package
from flows.s06_survey_info import s06_survey_info
from flows.s07_notice import s07_notice
from flows.s08_supplier_reply import s08_supplier_reply
from flows.s10_review import s10_review
from flows.s11_extract import s11_extract
from flows.s13_argument import s13_argument
from flows.s15_requirement import s15_requirement
from flows.s16_audit import s16_audit
from flows.s17_confirm import s17_final_confirmation
from flows.s18_review import s18_review
from flows.s19_method import s19_method
from flows.s20_execution import s20_execution

# 采购申请状态文案 → 续跑起始步骤（纯 UI：读采购申请列表状态列）
STATUS_TO_STEP = {
    "草稿": "S01",
    # 「待分配监督员」是旧流程状态；线上新流程确认/BT8 通过后直接「待分包」且监督员未分配，
    # 续跑必须先经过 S04（其内部幂等：已分配/监察中会跳过），不能直接跳 S05。
    "待分配监督员": "S04",
    "待分包": "S04",
    "待调研": "S06",
    "已驳回待修改": "S07",
    "待编制采购需求文件": "S15",
    "编制文件审批中": "S15",
    "待审计": "S16",
    # 新流程审计与编制并行，待审计时仍要先确保需求书已编制。
    # 各步骤内部会按当前状态跳过已完成动作。
    "审计通过待二次确认": "S17",
    "待审查与方式分配": "S18",
    "采购需求审查中": "S18",
    "待分配采购方式": "S19",
    "待发起采购执行": "S20",
}

@dataclass
class Step:
    step_id: str
    name: str
    run: object
    retryable: bool = True


@dataclass
class ChainResult:
    run_id: str
    status: str
    steps: list = field(default_factory=list)
    report_json: str = ""
    report_html: str = ""
    final_status: int | None = None
    error: str = ""


def build_steps(sessions: dict) -> list[Step]:
    S = sessions
    return [
        Step("S01", "创建采购申请（提交审批并自动通过）",
             lambda ctx: s01_apply(S["applicant"], ctx), retryable=False),
        Step("S04", "纪检主任分配监督员",
             lambda ctx: s04_supervisor(S["supervisor"], ctx)),
        Step("S05", "承办干事分包确认",
             lambda ctx: s05_package(S["applicant"], ctx)),
        Step("S06", "完善调研信息",
             lambda ctx: s06_survey_info(S["applicant"], ctx)),
        Step("S07", "发布调研公告（提交主任审核 → 主任审核 → 设置时间发布）",
             lambda ctx: s07_notice(S["applicant"], ctx, director_session=S["director"])),
        Step("S08", "供应商响应（3 家）",
             lambda ctx: s08_supplier_reply(
                 [S["supplier1"], S["supplier2"], S["supplier3"]], ctx)),
        Step("S10", "资格性审查（干事初审 + 主任审批）",
             lambda ctx: s10_review(S["applicant"], S["director"], ctx)),
        Step("S11", "线下论证规划（论证时间/地点）",
             lambda ctx: s11_extract(S["applicant"], ctx)),
        Step("S13", "线下论证（手填名单+标记组长+上传报告+提交）",
             lambda ctx: s13_argument(S["applicant"], ctx)),
        Step("S15", "采购需求书编制 + BT14",
             lambda ctx: s15_requirement(S["applicant"], S["director"], ctx)),
        Step("S16", "采购文件审计（初稿复核/推送/主审/复核/主任通过）",
             lambda ctx: s16_audit(
                 S["applicant"], S["auditor"], S["auditDirector"], S["director"], ctx,
                 reviewer_session=S.get("auditorReviewer"))),
        Step("S17", "终稿确认 + BT14",
             lambda ctx: s17_final_confirmation(S["applicant"], S["director"], ctx)),
        Step("S18", "三方需求审查（财务/审计/采购/纪检）",
             lambda ctx: s18_review(
                 S["applicant"], S["director"], S["finance"], S["hpAuditDirector"],
                 S["procurementDirector"], S["jjjcDirector"], ctx)),
        Step("S19", "采购方式分配 + BT6",
             lambda ctx: s19_method(
                 S["applicant"], S["director"], S["procurementDirector"],
                 S["officeDirector"], ctx)),
        Step("S20", "采购执行申请 + BT13",
             lambda ctx: s20_execution(
                 S["applicant"], S["director"], S["deptLeader"],
                 S["procurementDirector"], S["viceLeader"], S["vicePresident"], ctx)),
    ]


def resolve_resume(applicant_session, request_code: str = "",
                   run_id: str = "") -> tuple[str, str | None]:
    """根据申请单当前状态（页面文案）决定从哪一步续跑。返回 (step_id, status_text)。"""
    row = None
    if request_code:
        row = ui_state.find_request(applicant_session, request_code=request_code)
    if row is None and run_id:
        row = ui_state.find_request(applicant_session, name_prefix=run_id)
    if row is None:
        return "S01", None
    status_text = str(row.get("status") or "")
    if status_text == ui_state.REQ_PURCHASING:
        return "DONE", status_text
    return STATUS_TO_STEP.get(status_text, "S01"), status_text


def run_chain(sessions: dict, ctx: dict | None = None, run_id: str = "",
              start_from: str = "S01", retries: int = 1,
              resume: bool = False) -> ChainResult:
    """执行全链/续跑。ctx 可包含 request_code/project_name 等断点信息。"""
    ctx = dict(ctx or {})
    run_id = run_id or ctx.get("run_id") or new_run_id()
    ctx["run_id"] = run_id
    ctx.setdefault("project_name", f"{run_id}-全链")
    ctx.setdefault("survey_end_minutes", 1.5)
    reporter = Reporter(run_id)
    steps = build_steps(sessions)

    if resume:
        resolved, status = resolve_resume(
            sessions["applicant"],
            request_code=ctx.get("request_code", ""), run_id=run_id)
        print(f"[ORCH] 续跑解析：当前状态={status}，从 {resolved} 开始")
        if resolved == "DONE":
            reporter.stage("DONE", "已完成", "success")
            path = reporter.finish("success")
            return ChainResult(run_id, "success", [], str(path),
                               str(path.with_suffix(".html")), status)
        start_from = resolved

    ids = [s.step_id for s in steps]
    if start_from not in ids and start_from != "DONE":
        raise ValueError(f"未知起始步骤：{start_from}")
    start_index = 0 if start_from == "DONE" else ids.index(start_from)

    final_status = None
    error = ""
    for step in steps[start_index:]:
        attempt = 0
        while True:
            attempt += 1
            started = time.time()
            try:
                print(f"\n[ORCH] ▶ {step.step_id} {step.name}（第 {attempt} 次）")
                step.run(ctx)
                duration = int((time.time() - started) * 1000)
                reporter.stage(step.step_id, step.name, "success", duration)
                print(f"[ORCH] ✓ {step.step_id} OK（{duration/1000:.1f}s）")
                break
            except Exception as exc:  # noqa: BLE001 - 编排层统一记录失败
                duration = int((time.time() - started) * 1000)
                if attempt <= retries and step.retryable:
                    reporter.stage(step.step_id, step.name, "retrying", duration,
                                   error=str(exc)[:500], attempt=attempt)
                    print(f"[ORCH] ↻ {step.step_id} 失败，重试：{exc}")
                    time.sleep(3)
                    continue
                reporter.stage(step.step_id, step.name, "failed", duration,
                               error=str(exc)[:2000], attempt=attempt)
                error = f"{step.step_id} {step.name}: {exc}"
                print(f"[ORCH] ✗ {step.step_id} FAILED：{exc}")
                break
        if error:
            break

    if not error and ctx.get("request_code"):
        final_status = ui_state.request_status(sessions["applicant"], ctx["project_name"])
        if final_status != ui_state.REQ_PURCHASING:
            error = f"全链结束但申请单状态为 {final_status}，期望 {ui_state.REQ_PURCHASING}"

    status = "success" if not error else "failed"
    reporter.stage("RESULT", "全链结果", status, final_status=final_status,
                   requestCode=ctx.get("request_code", ""), error=error)
    json_path = reporter.finish(status)
    html_path = json_path.with_suffix(".html")
    if error:
        print(f"\n[ORCH] 全链失败：{error}")
        print(f"[ORCH] 报告：{json_path} / {html_path}")
    else:
        print(f"\n[ORCH] 全链完成：status={final_status} 采购中")
        print(f"[ORCH] 报告：{json_path} / {html_path}")
    return ChainResult(run_id, status, reporter.stages, str(json_path),
                       str(html_path), final_status, error)
