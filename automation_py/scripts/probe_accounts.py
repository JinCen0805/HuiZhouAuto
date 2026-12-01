#!/usr/bin/env python
"""只读探针：逐个账号登录，打印「角色键 → 账号 → 平台 → 期望角色 / 实际角色」。

用途：切到新环境（尤其生产）时，账号和角色显示名都会变。
先跑本脚本，把输出的「实际角色」回填到 ``fixtures/accounts.local.json`` 的 ``role`` 字段，
不用靠猜。找不到角色时脚本会打印该平台的全部可选角色名。

不发任何业务写操作，只做登录 + 打开平台首页。

用法（在 automation_py 目录，先设好 HP_ENV / HP_BASE_URL / HP_PASSWORD_*）：
    python scripts/probe_accounts.py                # 检查全部账号
    python scripts/probe_accounts.py --only director,supervisor
    python scripts/probe_accounts.py --list-roles   # 只列出各平台可选角色，不登录
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

from core.config import Config  # noqa: E402
from core.env_profile import accounts, accounts_file, environment, extra_accounts  # noqa: E402
from core.session import HttpSession  # noqa: E402

CFG = Config.load()


def all_roles() -> dict[str, tuple[str, str, str]]:
    merged = dict(accounts())
    merged.update(extra_accounts())
    return merged


def list_roles(with_role: str = "applicant") -> int:
    """登录一个账号后，列出各平台可选角色名（选择平台接口需要登录态）。"""
    role = all_roles().get(with_role)
    if not role:
        print(f"没有角色键 {with_role!r}（可选：{', '.join(all_roles())}）")
        return 1
    username, platform, keyword = role
    password = CFG.env("HP_PASSWORD_" + username.upper().replace("-", "_")) or CFG.env("HP_PASS")
    if not password:
        print(f"列角色需要先登录：请配置 HP_PASSWORD_{username.upper().replace('-', '_')}"
              f"（或用 --with 指定另一个已配密码的账号）")
        return 1
    session = HttpSession(base_url=CFG.base_url)
    session.login(username, password)
    resp = session.get("/Register/SelectPlatformAction/select.do")
    data = (resp.json() or {}).get("data") or {}
    platforms = {key: label for item in data.get("platform") or [] for key, label in item.items()}
    # roleCode 是「平台-角色」成对列表：[{平台密文: 平台名, 角色密文: 角色名}, ...]
    by_platform: dict[str, list[str]] = {}
    for item in data.get("roleCode") or []:
        platform_key = next((k for k in item if k in platforms), None)
        if not platform_key:
            continue
        for key, label in item.items():
            if key != platform_key:
                by_platform.setdefault(platforms[platform_key], []).append(label)
    print(f"环境={environment()}  地址={CFG.base_url}  用账号={username}")
    if not by_platform:
        print("没有取到任何可用角色：确认该账号在目标环境有权限。")
        return 1
    print("（下面列出的是**这个账号**在各平台下可选的角色，其他账号的可选项可能不同）")
    for platform_name, labels in by_platform.items():
        print(f"\n[{platform_name}]")
        for label in labels:
            print(f"  - {label}")
    return 0


def probe(only: set[str] | None) -> int:
    roles = all_roles()
    targets = {k: v for k, v in roles.items() if not only or k in only}
    if not targets:
        print(f"没有匹配的账号（可选：{', '.join(roles)}）")
        return 1

    print(f"环境={environment()}  地址={CFG.base_url}")
    print(f"账号文件：{accounts_file()} {'（存在）' if accounts_file().exists() else '（不存在，用内置值）'}")
    print("")

    failures = 0
    for role_key, (username, platform, keyword) in targets.items():
        password = CFG.env("HP_PASSWORD_" + username.upper().replace("-", "_")) or CFG.env("HP_PASS")
        if not password:
            print(f"[跳过] {role_key:20s} {username:12s} 未配置密码 "
                  f"HP_PASSWORD_{username.upper().replace('-', '_')}")
            continue
        session = HttpSession(base_url=CFG.base_url)
        try:
            session.login(username, password)
            session.goto_index(platform, keyword)
        except Exception as exc:  # noqa: BLE001 - 失败继续看下一个
            failures += 1
            print(f"[失败] {role_key:20s} {username:12s} {platform} "
                  f"期望角色 {keyword!r} → {str(exc)[:200]}")
            continue
        actual = getattr(session, "role", "") or ""
        mark = "OK  " if keyword in actual else "不符"
        if keyword not in actual:
            failures += 1
        print(f"[{mark}] {role_key:20s} {username:12s} {platform} "
              f"期望 {keyword!r} → 实际 {actual!r}")

    print("")
    if failures:
        print(f"有 {failures} 个账号失败或角色不符：先 --list-roles 看真实角色名，"
              f"再改 {accounts_file().name} 的 role 字段。")
        return 1
    print("全部账号登录成功且角色匹配。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="只读探针：账号登录与角色名核对")
    parser.add_argument("--only", default="", help="只检查指定角色键，逗号分隔，如 director,supplier1")
    parser.add_argument("--list-roles", action="store_true",
                        help="登录后列出各平台可选角色名（配合 --with 指定用哪个账号登录）")
    parser.add_argument("--with", default="applicant", dest="with_role",
                        help="--list-roles 时用哪个角色键的账号登录，默认 applicant")
    parser.add_argument("--allow-online", action="store_true",
                        help="允许在非本地环境（如生产）执行；不加时拒绝运行")
    parser.add_argument("--print-password-keys", action="store_true",
                        help="打印每个账号对应的密码键名，直接复制到 .env.local 填值即可")
    args = parser.parse_args()

    if args.print_password_keys:
        print("# 把下面每行填上密码，复制进 automation_py/.env.local（本文件不要提交）")
        by_key: dict[str, list[str]] = {}
        for role_key, (username, _platform, _keyword) in all_roles().items():
            key = "HP_PASSWORD_" + username.upper().replace("-", "_")
            by_key.setdefault(key, []).append(f"{role_key}/{username}")
        for key, owners in by_key.items():
            state = "已配置" if (CFG.env(key) or CFG.env("HP_PASS")) else "缺失"
            print(f"{key}=            # {'、'.join(owners)}（{state}）")
        return 0

    # 安全闸门：本脚本会真的登录目标环境。指向非本地时默认拒绝，避免手滑打到生产。
    if not CFG.is_local and not args.allow_online:
        print(f"拒绝执行：当前指向非本地环境（HP_ENV={environment()}，HP_BASE_URL={CFG.base_url}）。")
        print("本脚本会真实登录目标环境，只读但不该误触生产；确认无误请加 --allow-online。")
        return 2
    if not CFG.is_local:
        print(f"注意：将对非本地环境操作（{CFG.base_url}），仅做登录与角色核对，不写业务数据。")

    if args.list_roles:
        return list_roles(args.with_role)
    only = {x.strip() for x in args.only.split(",") if x.strip()} or None
    return probe(only)


if __name__ == "__main__":
    raise SystemExit(main())
