"""纪检监察平台审计只读接口——仅供 verify_online_result 等结果核对工具脚本使用。"""
from __future__ import annotations

JJJC_AUDIT = "/jjjc/purchaseAudit"


class AuditApi:
    def __init__(self, session):
        self.session = session

    def detail(self, audit_id: str) -> dict:
        body = self.session.api(f"{JJJC_AUDIT}/{audit_id}/detail").json() or {}
        if not body.get("success"):
            raise RuntimeError(f"审计详情查询失败：{str(body)[:300]}")
        return body.get("data") or {}
