"""审计列表查询接口（HP 侧）——仅供 verify_online_result 等只读核对工具脚本使用。"""
from __future__ import annotations

HP_AUDIT = "/HospitalProcurement/hospitalPurchaseAudit"


def audit_page(session, size: int = 100) -> list[dict]:
    body = session.api(f"{HP_AUDIT}/page?current=1&size={size}").json() or {}
    if not body.get("success"):
        raise RuntimeError(f"审计列表查询失败：{str(body)[:300]}")
    return (body.get("data") or {}).get("records") or []


def find_audit(session, project_code: str) -> dict | None:
    for row in audit_page(session):
        if row.get("projectCode") == project_code:
            return row
    return None
