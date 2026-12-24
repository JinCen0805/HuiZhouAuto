"""角色会话。

两种登录方式：
- ``HttpSession`` / ``login_http``：HTTP 登录（仅供 env_check、线上预检/核对等**工具脚本**使用）；
- ``BrowserSession.open()``：**纯 UI 登录**（登录页填表 + 选择平台/角色 + 页面跳转），
  自动化主链一律使用它；``BrowserSession.api()`` 会直接抛错，确保链路内不直调业务接口。

HTTP 登录链路（工具脚本用，已验证）：
1. GET  /Register/login/verification.do       建立 JSESSIONID
2. POST /Register/login/userLogin.do          password=MD5(明文), checkCode=服务端测试万能码
3. GET  /Register/SelectPlatformAction/select.do   返回平台/角色 AES 密文
4. POST /Register/SelectPlatformAction/gotoIndex.do 原样回传密文，返回目标系统 URL

UI 登录链路（主链用）：
1. /Register/public/newLogin/user_login_2.html：填 #username/#password/#code → 点 #loginBtn
2. 跳转 /Register/public/selectPlatform2/selectPlatform_2.html：按平台文案选卡片、按角色关键字选角色
3. 点卡片【进入】→ gotoIndex 跳转 → 落地 index.html，菜单就绪即完成；落地 URL 随 storageState 一起缓存
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import requests

from core.config import DEFAULT_BASE_URL, PACKAGE_ROOT

# 服务端 LoginAction 中内置的测试验证码（本地/测试环境用；生产应移除）
TEST_CAPTCHA = "qwe!@#"
LOGIN_URL = "/Register/public/newLogin/user_login_2.html"
PLATFORM_PAGE_PATTERN = r".*selectPlatform.*\.html.*"


@dataclass
class HttpSession:
    base_url: str = DEFAULT_BASE_URL
    timeout: int = 20
    http: requests.Session = field(default_factory=requests.Session)
    username: str | None = None
    platform: str | None = None
    role: str | None = None
    redirect_url: str | None = None

    def url(self, path: str) -> str:
        return path if path.startswith("http") else self.base_url + path

    def get(self, path: str, **kwargs) -> requests.Response:
        return self.http.get(self.url(path), timeout=self.timeout, **kwargs)

    def post(self, path: str, **kwargs) -> requests.Response:
        return self.http.post(self.url(path), timeout=self.timeout, **kwargs)

    def put(self, path: str, **kwargs) -> requests.Response:
        return self.http.put(self.url(path), timeout=self.timeout, **kwargs)

    def delete(self, path: str, **kwargs) -> requests.Response:
        return self.http.delete(self.url(path), timeout=self.timeout, **kwargs)

    # ── 登录链路 ──────────────────────────────────────────────
    def login(self, username: str, password: str) -> "HttpSession":
        self.username = username
        self.get("/Register/login/verification.do")
        resp = self.post(
            "/Register/login/userLogin.do",
            data={
                "username": username,
                "password": hashlib.md5(password.encode("utf-8")).hexdigest(),
                "checkCode": TEST_CAPTCHA,
                "SimplePwd": "0",
            },
        )
        try:
            body = resp.json()
        except ValueError as exc:  # 非 JSON 视为失败
            raise RuntimeError(f"登录响应非 JSON：{resp.status_code} {resp.text[:200]}") from exc
        if not body.get("success"):
            raise RuntimeError(f"登录失败（{username}）：{body.get('mgs') or body}")
        return self

    def select_platform(self, platform_label: str, role_keyword: str | None = None) -> tuple[str, str]:
        """返回 (platform_key, role_key)；密文原样回传，不解密。

        role_keyword：按角色显示名关键字选择（多角色账号必须显式指定，
        例如 bailu 的采购交易系统默认第一个角色是“专家评委”而非“采购执行部门主任”）。
        """
        resp = self.get("/Register/SelectPlatformAction/select.do")
        data = (resp.json() or {}).get("data") or {}
        platform_key = None
        for item in data.get("platform") or []:
            for key, label in item.items():
                if label == platform_label:
                    platform_key = key
        if not platform_key:
            raise RuntimeError(f"未找到平台：{platform_label}；可选：{data.get('platform')}")
        candidates: list[tuple[str, str]] = []
        for item in data.get("roleCode") or []:
            if platform_key in item:
                for key, label in item.items():
                    if key != platform_key:
                        candidates.append((key, label))
        if not candidates:
            raise RuntimeError(f"平台 {platform_label} 未找到可用角色")
        role_key, role_label = candidates[0]
        if role_keyword:
            matched = [c for c in candidates if role_keyword in c[1]]
            if not matched:
                raise RuntimeError(
                    f"平台 {platform_label} 未找到角色（关键字 {role_keyword!r}）；"
                    f"可选：{[c[1] for c in candidates]}"
                )
            role_key, role_label = matched[0]
        self.platform = platform_label
        self.role = role_label
        return platform_key, role_key

    def goto_index(self, platform_label: str, role_keyword: str | None = None) -> str:
        platform_key, role_key = self.select_platform(platform_label, role_keyword)
        resp = self.post(
            "/Register/SelectPlatformAction/gotoIndex.do",
            data={
                "platform": platform_key,
                "roleCode": role_key,
                "macAddress": "",
                "ipAddress": "",
            },
        )
        body = resp.json() or {}
        if not body.get("success") or not body.get("data"):
            raise RuntimeError(f"gotoIndex 失败：{body}")
        self.redirect_url = body["data"]
        return self.redirect_url

    def cookie_header(self) -> str:
        return "; ".join(f"{c.name}={c.value}" for c in self.http.cookies)

    def api(self, path: str, method: str = "GET", **kwargs):
        """与 BrowserSession.api 同签名：带 cookie 直调接口。"""
        headers = {"Accept": "application/json"}
        headers.update(kwargs.pop("headers", {}))
        return self.http.request(method, self.url(path), headers=headers, **kwargs)

    def cookie_list(self) -> list[dict]:
        from urllib.parse import urlparse

        domain = urlparse(self.base_url).hostname or "127.0.0.1"
        return [
            {"name": c.name, "value": c.value, "domain": domain, "path": "/"}
            for c in self.http.cookies
        ]

    def menu_json(self) -> dict:
        resp = self.get(
            "/nodeJs/menu_Json",
            headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
        )
        return resp.json() or {}


def login_http(username: str, password: str, platform_label: str = "采购交易系统",
               base_url: str = DEFAULT_BASE_URL,
               role_keyword: str | None = None) -> HttpSession:
    """登录并进入目标平台，返回带 cookie 的会话（失败抛 RuntimeError）。"""
    session = HttpSession(base_url=base_url)
    session.login(username, password)
    redirect = session.goto_index(platform_label, role_keyword)
    # 线上（以及部分本地环境）必须在选择平台后访问一次 index/token 地址，
    # 业务系统才会建立自己的会话；否则后续接口报「系统异常」。
    session.get(redirect)
    return session


# ── 浏览器会话：HTTP 登录 + Playwright context + storageState 缓存 ──────────
STATE_DIR = PACKAGE_ROOT / ".sessions"
STATE_TTL_SECONDS = 47 * 3600  # 略小于服务端 Redis 48h


class BrowserSession:
    """角色会话：HTTP 登录拿 cookie → 注入 Playwright context → 打开首页。

    - storageState 缓存：`use_cache=True` 时先复用 `.sessions/{user}-{platform}.json`，
      再用 `menu_Json` 校验；失效则自动回退到 HTTP 重新登录（失效重登）。
    - 同一 Browser 可创建多个角色 context，互不干扰。
    """

    def __init__(self, browser, cfg, username: str, platform: str = "采购交易系统",
                 role_keyword: str | None = None, headless: bool = True,
                 use_cache: bool = False):
        self.browser = browser
        self.cfg = cfg
        self.username = username
        self.platform = platform
        self.role_keyword = role_keyword
        self.use_cache = use_cache
        self.http: HttpSession | None = None
        self.context = None
        self.page = None
        self.role = None

    @property
    def state_path(self) -> Path:
        safe = f"{self.username}-{self.platform}-{self.cfg.host}".replace("/", "_")
        return STATE_DIR / f"{safe}.json"

    def open(self) -> "BrowserSession":
        """纯 UI 登录：登录页填表 → 选平台/角色 → 落地页；失败才抛错。"""
        if self.use_cache and self._cached_state_fresh() and self._try_cached():
            return self
        self._ui_login()
        return self

    def _landing_path(self) -> Path:
        return self.state_path.with_suffix(".url")

    def _ui_login(self, max_attempts: int = 4, retries: int = 1) -> None:
        """纯 UI 登录：登录页填表（验证码走 OCR）→ 选平台/角色 → 落地页。

        单次尝试里任何一步 Playwright 超时都按瞬态处理：关掉本次 context，从登录页
        整个重来，最多 ``retries`` 次，仍失败抛最后一次的错误。线上偶发的是平台
        选择页 ``.body-con .item`` 不渲染——卡片完全依赖 ``select.do``，生产上该
        接口异常时断连/空白而不是报可读错误（2026-12-24 cy-byd 作为第 17 个账号
        因此卡满 40s、整链失败）。密码错/验证码连错由 ``max_attempts`` 处理后抛
        RuntimeError，平台页没有目标平台是账号配置问题，都不在这里重试。
        """
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

        for attempt in range(retries + 1):
            try:
                self._ui_login_once(max_attempts)
                return
            except PlaywrightTimeoutError as exc:
                if attempt >= retries:
                    raise
                lines = str(exc).splitlines()
                detail = next((ln.strip().lstrip("- ").strip() for ln in lines if "waiting for" in ln),
                              lines[0] if lines else "")
                print(f"[登录] {self.username} UI 登录超时（{detail}），关闭会话后重试 "
                      f"{attempt + 1}/{retries}")
                self.close()

    def _ui_login_once(self, max_attempts: int) -> None:
        """一次完整的 UI 登录尝试：新建 context → 登录页 → 选平台/角色 → 落地页。"""
        from core import browser as browser_helpers
        from core.captcha import recognize

        self.role = None
        self.context = browser_helpers.new_context(self.browser)
        self.page = self.context.new_page()
        page = self.page
        page.goto(self.cfg.base_url + LOGIN_URL, wait_until="domcontentloaded",
                  timeout=30000)
        page.locator("#username").wait_for(state="visible", timeout=30000)
        password = self.cfg.password(self.username)
        last_error = ""
        for attempt in range(1, max_attempts + 1):
            page.fill("#username", self.username)
            page.fill("#password", password)
            if page.locator("#codeImg").count() > 0:
                if attempt > 1:
                    page.locator("#codeImg").click()  # 换一张验证码
                    page.wait_for_timeout(600)
                code = recognize(page.locator("#codeImg").screenshot())
                if not code:
                    last_error = "验证码识别为空"
                    continue
                page.fill("#code", code)
            page.locator("#loginBtn").click()
            try:
                page.wait_for_url(re.compile(PLATFORM_PAGE_PATTERN), timeout=8000)
                break
            except Exception as exc:  # noqa: BLE001 - 识别错/密码错都会留在此页
                last_error = self._login_error_text() or str(exc)[:120]
                browser_helpers.close_all_layers(page)
                page.wait_for_timeout(500)
        else:
            fallback = self._login_error_text()
            raise RuntimeError(
                f"登录失败（{self.username}，{max_attempts} 次）：{fallback or last_error}")
        if "/Register/system/selectPlatform/" in page.url:
            # 老版平台选择页：切到与公共门户一致的新版选择页（同一登录态）
            page.goto(self.cfg.base_url + "/Register/public/selectPlatform2/selectPlatform_2.html",
                      wait_until="domcontentloaded", timeout=30000)
        self._select_platform_role()
        page.wait_for_selector("#menu li", state="attached", timeout=40000)
        self.role = self.role or ""
        self._save_state()

    def _login_error_text(self) -> str:
        try:
            texts = []
            for sel in (".layui-layer-msg", ".layui-layer-content", ".layui-layer-dialog"):
                loc = self.page.locator(sel)
                for i in range(min(loc.count(), 2)):
                    t = (loc.nth(i).inner_text() or "").strip()
                    if t:
                        texts.append(t)
            return " / ".join(texts)[:200]
        except Exception:  # noqa: BLE001
            return ""

    def _select_platform_role(self) -> None:
        """平台/角色选择页：按平台文案选卡片，按角色关键字选角色，点【进入】跳转。"""
        page = self.page
        target = "纪检监察平台" if "纪检" in (self.platform or "") else "采购交易系统"
        page.wait_for_selector(".body-con .item", state="visible", timeout=40000)
        cards = page.locator(".body-con .item")
        card = None
        for i in range(cards.count()):
            text = cards.nth(i).locator(".platform").inner_text() or ""
            if target in text:
                card = cards.nth(i)
                break
        if card is None:
            texts = [cards.nth(i).locator(".platform").inner_text() for i in range(cards.count())]
            raise RuntimeError(f"平台选择页没有 {target}；可选：{texts}")
        radios = card.locator("input[type=radio]")
        chosen = None
        for i in range(radios.count()):
            title = radios.nth(i).get_attribute("title") or ""
            if self.role_keyword and self.role_keyword in title:
                chosen = radios.nth(i)
                break
        if chosen is None and radios.count() > 0:
            chosen = radios.first
        if chosen is not None:
            title = chosen.get_attribute("title") or ""
            # Layui form.render 后原生 radio 是 display:none，必须点可见的 .layui-form-radio
            visible = card.locator(".roleCode .layui-form-radio",
                                   has_text=self.role_keyword or title).first
            if visible.count() > 0 and visible.is_visible():
                visible.click()
            else:
                chosen.evaluate(
                    "el => { el.checked = true;"
                    " el.dispatchEvent(new Event('click', {bubbles: true}));"
                    " el.dispatchEvent(new Event('change', {bubbles: true})); }")
            checked_title = card.evaluate(
                """() => { const el = document.querySelector(
                        '.body-con .item .roleCode input[type=radio]:checked, '
                        + '.body-con .item .roleCode input[type=radio]');
                    return el ? (el.getAttribute('title') || '') : ''; }""")
            self.role = title
            if visible.count() > 0 and visible.is_visible() and self.role_keyword \
                    and self.role_keyword not in (checked_title or ""):
                # 个别环境渲染节点点选未生效：兜底用原生事件
                chosen.evaluate(
                    "el => { el.checked = true;"
                    " el.dispatchEvent(new Event('change', {bubbles: true})); }")
        card.locator(".item-right").click()

    def _cached_state_fresh(self) -> bool:
        path = self.state_path
        if not path.exists():
            return False
        import time

        return (time.time() - path.stat().st_mtime) < STATE_TTL_SECONDS

    def _try_cached(self) -> bool:
        from core import browser as browser_helpers

        landing = ""
        try:
            landing = self._landing_path().read_text(encoding="utf-8").strip()
        except Exception:  # noqa: BLE001 - 无落地 URL 时回退首页
            landing = ""
        try:
            ctx = browser_helpers.new_context(self.browser, storage_state=str(self.state_path))
            page = ctx.new_page()
            page.goto(landing or (self.cfg.base_url + browser_helpers.HP_INDEX),
                      wait_until="domcontentloaded", timeout=30000)
            try:
                page.wait_for_selector("#menu li", state="attached", timeout=20000)
            except Exception:  # noqa: BLE001
                pass
            menu = page.evaluate(
                """async () => {
                    const r = await fetch('/nodeJs/menu_Json');
                    return await r.json();
                }"""
            )
            if isinstance(menu, dict) and menu.get("success") and isinstance(menu.get("content"), list) \
                    and menu["content"]:
                try:
                    role = self._role_path().read_text(encoding="utf-8").strip()
                except Exception:  # noqa: BLE001
                    role = ""
                if not role:
                    # 旧缓存没有角色信息：按缓存失效处理，重新走 UI 登录（会补齐 sidecar）
                    ctx.close()
                    return False
                self.context, self.page = ctx, page
                self.role = role
                return True
            ctx.close()
        except Exception:  # noqa: BLE001 - 缓存失效属于预期路径，回退重登
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass
        return False

    def _menu_ok(self) -> bool:
        menu = self.page.evaluate(
            """async () => {
                const r = await fetch('/nodeJs/menu_Json');
                return await r.json();
            }"""
        )
        return bool(isinstance(menu, dict) and menu.get("success")
                    and isinstance(menu.get("content"), list) and menu["content"])

    def _role_path(self) -> Path:
        return self.state_path.with_suffix(".role")

    def _save_state(self) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            self.context.storage_state(path=str(self.state_path))
            self._landing_path().write_text(self.page.url, encoding="utf-8")
            self._role_path().write_text(self.role or "", encoding="utf-8")
        except Exception:  # noqa: BLE001 - 缓存失败不影响主流程
            pass

    # ── 页面操作快捷方法 ────────────────────────────────────
    def open_module(self, url: str, title: str = "", node_id: str = ""):
        from core import browser as browser_helpers

        if self.page is None:
            raise RuntimeError("会话未打开：先调用 open()")
        return browser_helpers.open_module(self.page, url, title, node_id)

    def api(self, path: str, method: str = "GET", **kwargs):
        """纯 UI 模式下禁止自动化直调业务接口（工具脚本请用 login_http/HttpSession）。"""
        raise RuntimeError(
            f"纯 UI 模式禁止直调接口：{path}（自动化主链只做页面操作；"
            f"env_check / probe / verify 等工具脚本请用 login_http）")

    def close(self) -> None:
        if self.context is not None:
            try:
                self.context.close()
            except Exception:  # noqa: BLE001
                pass
        self.context = None
        self.page = None
