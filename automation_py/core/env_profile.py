"""环境账号配置：内置 local / online 两套，可被本地文件和环境变量覆盖。

优先级（高 → 低）：

1. 环境变量 ``HP_ACCOUNT_<ROLE>``（只覆盖账号名，如 ``HP_ACCOUNT_DIRECTOR=somelogin``）
2. 账号文件 ``fixtures/accounts.local.json``（gitignored；换一套账号只改这个文件）
3. 内置 ``LOCAL_ACCOUNTS`` / ``ONLINE_ACCOUNTS``

只存账号名 / 平台 / 角色关键字，**不存密码**（密码从环境变量或 ``.env.local`` 读取）。

角色键（applicant / director / …）是自动化内部的键，**不是系统的角色码**；
真正和系统对齐的是「平台文案」和「角色显示名关键字」（见 ``core/session.select_platform``）。
换环境时角色键不用改，改账号、密码、地址即可；角色显示名不同时用
``scripts/probe_accounts.py`` 打印真实角色名再回填。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from core.config import PACKAGE_ROOT

ACCOUNTS_FILE = PACKAGE_ROOT / "fixtures" / "accounts.local.json"
ACCOUNTS_EXAMPLE = PACKAGE_ROOT / "fixtures" / "accounts.example.json"

# 流程编排用到的 16 个必需角色（run_full_chain 会按这些键建会话）
FLOW_ROLES = (
    "applicant", "supervisor", "director", "auditor", "auditDirector", "finance",
    "hpAuditDirector", "procurementDirector", "jjjcDirector", "officeDirector",
    "deptLeader", "viceLeader", "vicePresident", "supplier1", "supplier2", "supplier3",
)

# 可选角色：账号文件里配了才加载、才登录，没配时流程遇到对应环节会明确报错。
# auditorReviewer = 纪检审计「复核审计员」（2026-12-08 起主审提交后必须由另一名审计员复核）。
OPTIONAL_FLOW_ROLES = ("auditorReviewer",)

LOCAL_ACCOUNTS = {
    "applicant": ("cbbm1", "采购交易系统", "承办部门经办"),
    "supervisor": ("jjzr", "纪检监察平台", "纪检监察主任"),
    "director": ("zhaoliu", "采购交易系统", "承办部门主任"),
    "auditor": ("sjyj", "纪检监察平台", "审计员"),
    "auditDirector": ("sjbzr", "纪检监察平台", "审计部主任"),
    "finance": ("zhoujiu", "采购交易系统", "财务部主任"),
    "hpAuditDirector": ("sjbzr", "采购交易系统", "审计部主任"),
    "procurementDirector": ("bailu", "采购交易系统", "采购执行部门主任"),
    "jjjcDirector": ("jjzr", "采购交易系统", "纪检主任"),
    "officeDirector": ("baiqi", "采购交易系统", "医院办公室主任"),
    "deptLeader": ("libai", "采购交易系统", "承办部门分管院领导"),
    "viceLeader": ("fgld", "采购交易系统", "分管领导"),
    "vicePresident": ("fgyld", "采购交易系统", "分管院领导"),
    "supplier1": ("ybjcsgys1", "采购交易系统", "供应商"),
    "supplier2": ("ybjcsgys2", "采购交易系统", "供应商"),
    "supplier3": ("ybjcsgys3", "采购交易系统", "供应商"),
}

ONLINE_ACCOUNTS = {
    "applicant": ("cbbm1", "采购交易系统", "承办部门经办"),
    "supervisor": ("jjzr", "纪检监察平台", "纪检监察主任"),
    "director": ("zhaoliu", "采购交易系统", "承办部门主任"),
    "auditor": ("sjyj", "纪检监察平台", "审计员"),
    "auditDirector": ("sjbzr", "纪检监察平台", "审计部主任"),
    "finance": ("zhoujiu", "采购交易系统", "财务部主任"),
    "hpAuditDirector": ("sjbzr", "采购交易系统", "审计部主任"),
    "procurementDirector": ("bailu", "采购交易系统", "采购执行部门主任"),
    "jjjcDirector": ("jjzr", "采购交易系统", "纪检主任"),
    "officeDirector": ("baiqi", "采购交易系统", "医院办公室主任"),
    "deptLeader": ("libai", "采购交易系统", "承办部门分管院领导"),
    "viceLeader": ("fgld", "采购交易系统", "分管领导"),
    "vicePresident": ("fgyld", "采购交易系统", "分管院领导"),
    # 线上供应商测试账号（与本地同一套团队账号，密码见 .env.local 的 HP_PASSWORD_YBJCSGYS*）
    "supplier1": ("ybjcsgys1", "采购交易系统", "供应商"),
    "supplier2": ("ybjcsgys2", "采购交易系统", "供应商"),
    "supplier3": ("ybjcsgys3", "采购交易系统", "供应商"),
}

# 不参与流程编排、只用于自检的账号（env_check 会逐个登录）
EXTRA_ACCOUNTS = {"expert": ("cy-zj1", "采购交易系统", "专家")}


def _setting(name: str) -> str:
    """进程环境变量优先，其次环境配置文件（HP_ENV_FILE 指向的 .env.*）。"""
    value = (os.environ.get(name) or "").strip()
    if value:
        return value
    from core.config import load_env_file

    return (load_env_file().get(name) or "").strip()


def environment() -> str:
    return (_setting("HP_ENV") or "local").lower() or "local"


def accounts_file() -> Path:
    """账号文件路径；可用 HP_ACCOUNTS_FILE（环境变量或环境配置文件里）指向别处。"""
    override = _setting("HP_ACCOUNTS_FILE")
    return Path(override) if override else ACCOUNTS_FILE


def _parse_spec(role: str, spec) -> tuple[str, str, str] | None:
    """支持 {"username","platform","role"} 和 ["账号","平台","角色关键字"] 两种写法。"""
    if isinstance(spec, dict):
        username = str(spec.get("username") or "").strip()
        platform = str(spec.get("platform") or "").strip()
        keyword = str(spec.get("role") or spec.get("role_keyword") or "").strip()
    elif isinstance(spec, (list, tuple)) and len(spec) == 3:
        username, platform, keyword = (str(x).strip() for x in spec)
    else:
        return None
    if not (username and platform and keyword):
        print(f"[账号] 忽略配置不完整的角色 {role}（需要 username/platform/role 三项）")
        return None
    return username, platform, keyword


def load_accounts_file() -> dict[str, tuple[str, str, str]]:
    """读取账号文件；文件不存在返回空字典（不报错，回落内置值）。"""
    path = accounts_file()
    if not path.exists():
        return {}
    try:
        # utf-8-sig：Windows 记事本/PowerShell 写出的 JSON 常带 BOM，不能因此读失败
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[账号] 读取 {path.name} 失败，改用内置账号：{exc}")
        return {}
    roles = data.get("roles") if isinstance(data, dict) else None
    if not isinstance(roles, dict):
        print(f"[账号] {path.name} 缺少 roles 对象，改用内置账号")
        return {}
    parsed: dict[str, tuple[str, str, str]] = {}
    for role, spec in roles.items():
        if role.startswith("_"):
            continue
        item = _parse_spec(role, spec)
        if item:
            parsed[role] = item
    return parsed


def _overlaid(base: dict[str, tuple[str, str, str]],
              wanted: tuple[str, ...] | None = None) -> dict[str, tuple[str, str, str]]:
    file_roles = load_accounts_file()
    merged = dict(base)
    for role, spec in file_roles.items():
        if wanted is None or role in wanted:
            merged[role] = spec
    for role in list(merged):
        env_user = _setting(f"HP_ACCOUNT_{role.upper()}")
        if env_user:
            merged[role] = (env_user, merged[role][1], merged[role][2])
    if wanted is not None:
        merged = {role: merged[role] for role in wanted if role in merged}
    return merged


def accounts() -> dict[str, tuple[str, str, str]]:
    """流程编排角色：16 个必需角色 + 账号文件里配置了的可选角色（如 auditorReviewer）。"""
    base = ONLINE_ACCOUNTS if environment() == "online" else LOCAL_ACCOUNTS
    return _overlaid(base, FLOW_ROLES + OPTIONAL_FLOW_ROLES)


def extra_accounts() -> dict[str, tuple[str, str, str]]:
    """仅自检用的账号（如专家评委）。"""
    file_roles = load_accounts_file()
    merged = dict(EXTRA_ACCOUNTS)
    skip = set(FLOW_ROLES) | set(OPTIONAL_FLOW_ROLES)
    for role, spec in file_roles.items():
        if role not in skip:
            merged[role] = spec
    for role in list(merged):
        env_user = _setting(f"HP_ACCOUNT_{role.upper()}")
        if env_user:
            merged[role] = (env_user, merged[role][1], merged[role][2])
    return merged
