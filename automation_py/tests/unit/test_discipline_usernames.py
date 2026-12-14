"""本地纪检账号登录 key 同步名单：必须覆盖账号配置里的全部纪检角色（含可选复核审计员）。

背景：2026-12-08 起纪检审计改为「主审 → 复核审计员 → 主任」，本地新增可选角色
auditorReviewer（sjyy）。同步名单原先写死 jjzr/sjyj/sjbzr，复核审计员登录后 DB7 没有
key → 纪检列表/接口 401「登录已过期」，S16 复核步骤必失败。
"""
from __future__ import annotations

import json

from scripts.local_env import discipline_usernames


def test_builtin_fallback_covers_core_discipline_roles(tmp_path, monkeypatch):
    """没有自定义账号文件时，至少覆盖内置的三个纪检角色。"""
    monkeypatch.setenv("HP_ACCOUNTS_FILE", str(tmp_path / "not-exist.json"))
    users = discipline_usernames()
    assert {"jjzr", "sjyj", "sjbzr"} <= set(users)


def test_accounts_file_reviewer_is_synced(tmp_path, monkeypatch):
    """账号文件配置了自定义复核审计员时，同步名单随之变化（不写死账号名）。"""
    path = tmp_path / "accounts.json"
    path.write_text(json.dumps({
        "roles": {
            "auditorReviewer": {"username": "reviewer-x", "platform": "纪检监察平台", "role": "审计员"},
            "auditor": {"username": "auditor-y", "platform": "纪检监察平台", "role": "审计员"},
            "applicant": {"username": "applicant-z", "platform": "采购交易系统", "role": "承办部门经办"},
        }
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("HP_ACCOUNTS_FILE", str(path))
    users = discipline_usernames()
    assert "reviewer-x" in users
    assert "auditor-y" in users
    assert "applicant-z" not in users
