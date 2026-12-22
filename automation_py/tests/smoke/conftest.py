"""冒烟测试夹具：启动一次 Chromium，按角色创建 BrowserSession（session 级复用）。"""
from __future__ import annotations

import pytest

from core import browser as browser_helpers
from core.env_profile import accounts as _env_accounts
from core.session import BrowserSession

# 冒烟只登录这 5 个角色。账号跟全链同一来源（账号文件 / HP_ACCOUNT_*），
# 不写死本地测试号，否则生产环境会去找不存在的 HP_PASSWORD_CBBM1。
_FLOW = _env_accounts()
ROLE_SPECS = {
    "applicant": _FLOW["applicant"],
    "director": _FLOW["director"],
    "supervisor": _FLOW["supervisor"],
    "auditor": _FLOW["auditor"],
    "supplier": _FLOW["supplier1"],
}


@pytest.fixture(scope="session")
def smoke_browser(playwright_instance, config):
    browser = browser_helpers.launch(playwright_instance, config, headless=True)
    yield browser
    browser.close()


@pytest.fixture(scope="session")
def smoke_sessions(smoke_browser, config):
    sessions: dict[str, BrowserSession] = {}
    for role, (username, platform, role_keyword) in ROLE_SPECS.items():
        session = BrowserSession(
            smoke_browser, config, username, platform, role_keyword=role_keyword,
            use_cache=True,
        )
        session.open()
        sessions[role] = session
    _sync_discipline_keys(config)
    yield sessions
    for session in sessions.values():
        session.close()


def _sync_discipline_keys(config) -> None:
    """本地栈 registers 写 Redis DB9、纪检服务读 DB7；登录后同步一次，避免纪检用例 401。"""
    from scripts.local_env import sync_discipline_keys_if_local

    synced = sync_discipline_keys_if_local(config)
    if synced:
        print(f"[smoke] 纪检/审计登录 key 已同步到 Redis DB7：{synced}")
