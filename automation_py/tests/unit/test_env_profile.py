"""账号配置加载：文件覆盖 / 环境变量覆盖 / 内置回落，以及角色键与系统角色的边界。"""
from __future__ import annotations

import json

from core.env_profile import (
    FLOW_ROLES,
    OPTIONAL_FLOW_ROLES,
    accounts,
    accounts_file,
    extra_accounts,
    load_accounts_file,
)

SAMPLE = {
    "roles": {
        "director": {"username": "prod-director", "platform": "采购交易系统", "role": "承办部门主任"},
        "supplier1": ["prod-sup1", "采购交易系统", "供应商"],
        "expert": {"username": "prod-expert", "platform": "采购交易系统", "role": "专家评委"},
        "_注释": "以下划线开头的键会被忽略",
    }
}


def _write_accounts(tmp_path, monkeypatch, payload) -> None:
    path = tmp_path / "accounts.local.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("HP_ACCOUNTS_FILE", str(path))


def test_builtin_accounts_cover_all_flow_roles():
    data = accounts()
    # 16 个流程角色顺序稳定；账号文件里配置的可选角色（如 auditorReviewer）追加在后
    assert tuple(data)[:len(FLOW_ROLES)] == FLOW_ROLES
    assert set(data) - set(FLOW_ROLES) <= set(OPTIONAL_FLOW_ROLES)
    assert data["applicant"][0]
    assert all(len(spec) == 3 for spec in data.values())


def test_file_overrides_username_and_supports_list_form(tmp_path, monkeypatch):
    _write_accounts(tmp_path, monkeypatch, SAMPLE)
    data = accounts()
    assert data["director"] == ("prod-director", "采购交易系统", "承办部门主任")
    assert data["supplier1"] == ("prod-sup1", "采购交易系统", "供应商")
    # 没写的角色回落内置值
    assert data["applicant"][0] == "cbbm1"


def test_file_extra_role_goes_to_extra_accounts(tmp_path, monkeypatch):
    _write_accounts(tmp_path, monkeypatch, SAMPLE)
    extras = extra_accounts()
    assert extras["expert"][0] == "prod-expert"
    assert "expert" not in accounts()


def test_env_var_wins_over_file(tmp_path, monkeypatch):
    _write_accounts(tmp_path, monkeypatch, SAMPLE)
    monkeypatch.setenv("HP_ACCOUNT_DIRECTOR", "from-env")
    assert accounts()["director"][0] == "from-env"
    # 平台和角色关键字保持不变
    assert accounts()["director"][1:] == ("采购交易系统", "承办部门主任")


def test_missing_file_falls_back_to_builtin(tmp_path, monkeypatch):
    monkeypatch.setenv("HP_ACCOUNTS_FILE", str(tmp_path / "not-exist.json"))
    assert accounts()["director"][0] == "zhaoliu"
    assert load_accounts_file() == {}


def test_broken_file_falls_back_to_builtin(tmp_path, monkeypatch):
    path = tmp_path / "accounts.local.json"
    path.write_text("{ not json", encoding="utf-8")
    monkeypatch.setenv("HP_ACCOUNTS_FILE", str(path))
    assert accounts()["director"][0] == "zhaoliu"


def test_file_with_bom_is_readable(tmp_path, monkeypatch):
    """Windows 记事本/PowerShell 写出的 JSON 带 BOM，不能被当成坏文件。"""
    path = tmp_path / "accounts.local.json"
    path.write_text(json.dumps(SAMPLE, ensure_ascii=False), encoding="utf-8-sig")
    monkeypatch.setenv("HP_ACCOUNTS_FILE", str(path))
    assert accounts()["director"][0] == "prod-director"


def test_incomplete_role_is_ignored(tmp_path, monkeypatch):
    _write_accounts(tmp_path, monkeypatch,
                    {"roles": {"director": {"username": "only-name"}}})
    assert accounts()["director"][0] == "zhaoliu"


def test_default_accounts_file_is_gitignored_location():
    # 默认路径在 fixtures 下，且文件名是 accounts.local.json（.gitignore 已忽略）
    assert accounts_file().name == "accounts.local.json"
