"""浏览器工厂与页面操作 helper：打开首页、changeView 开模块、iframe/弹窗定位。

本系统结构：
- 顶层 index.html（HP 或纪检监察平台）→ 左侧动态菜单 → 中央 layui tab + iframe；
- 弹窗两套：HCUI.popDialog.confirm/msg 弹在 top；layer.open 表单弹窗可能在当前 iframe。
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from core.config import Config

HP_INDEX = "/HospitalProcurement/index.html"
DISCIPLINE_INDEX = "/DisciplineInspection/index.html"
MENU_READY_SELECTOR = "#menu li"
PAGE_READY_TIMEOUT_MS = 20000


def chromium_path(cfg: Config | None = None) -> str:
    """返回显式指定的 Chromium 路径；未指定且默认路径不存在时返回空串。

    空串表示"用 Playwright 自带的浏览器"（`python -m playwright install chromium` 装的那个），
    这样别人 clone 仓库后不必改代码就能跑。若用 HP_CHROMIUM 显式指定了错误路径，则直接报错。
    """
    cfg = cfg or Config.load()
    raw = (cfg.chromium_path or "").strip()
    if raw and Path(raw).exists():
        return raw
    if getattr(cfg, "chromium_from_env", False):
        raise FileNotFoundError(f"HP_CHROMIUM 指向的浏览器不存在：{raw}")
    return ""


def launch(playwright, cfg: Config | None = None, headless: bool = True):
    """启动 Chromium，返回 Browser。

    优先用显式指定的可执行文件；没有则交给 Playwright 自带的浏览器。
    """
    executable = chromium_path(cfg)
    if executable:
        return playwright.chromium.launch(executable_path=executable, headless=headless)
    return playwright.chromium.launch(headless=headless)


def new_context(browser, cookies: list[dict] | None = None, storage_state: str | dict | None = None,
                viewport: dict | None = None):
    ctx = browser.new_context(
        viewport=viewport or {"width": 1600, "height": 900},
        locale="zh-CN",
        storage_state=storage_state,
    )
    if cookies:
        ctx.add_cookies(cookies)
    return ctx


def open_url(page, url: str, timeout_ms: int = 30000):
    """打开任意业务入口（含登录后 token 跳转地址），等待页面可用。"""
    page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    try:
        page.wait_for_selector(MENU_READY_SELECTOR, state="attached", timeout=timeout_ms)
    except Exception:  # noqa: BLE001 - 部分入口菜单异步加载，交给调用方校验
        pass


def open_hp(page, base_url: str, timeout_ms: int = 30000):
    """打开 HP 首页（或纪检监察平台跳转后的首页），等待动态菜单渲染。"""
    page.goto(base_url + HP_INDEX, wait_until="domcontentloaded", timeout=timeout_ms)
    # 纪检监察平台会由 /HospitalProcurement/view/disciplineInspection/index.html JS 跳转
    try:
        page.wait_for_url(re.compile(r".*(HospitalProcurement|DisciplineInspection)/index\.html.*"),
                          timeout=timeout_ms)
    except Exception:  # noqa: BLE001 - URL 正则兼容失败不阻断，继续等菜单
        pass
    page.wait_for_selector(MENU_READY_SELECTOR, timeout=timeout_ms)
    return page


def _frame_visible(frame) -> bool:
    """iframe 元素当前是否可见（模块切走时 changeView 会把旧 iframe 隐藏而不是销毁）。"""
    try:
        if frame.is_detached():
            return False
        return bool(frame.frame_element().evaluate(
            "el => !!(el.offsetParent || el.getClientRects().length)"))
    except Exception:  # noqa: BLE001 - detached/未挂载按不可见处理
        return False


def content_ready(frame, timeout_ms: int = 5000) -> bool:
    """模块文档是否真的有布局（DOM body 宽度 > 0）。

    外壳在标签切换/弹窗收尾时偶尔把模块文档的 body 压成 0 宽（innerWidth 正常、
    DOM 与行文本都在，但 Playwright 的 `:visible`/fill 全部失效），此时需要重新激活模块。
    """
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        try:
            if not frame.is_detached() and frame.evaluate(
                    "() => !!document.body && document.body.getBoundingClientRect().width > 0"):
                return True
        except Exception:  # noqa: BLE001 - 文档切换中，重试
            pass
        time.sleep(0.2)
    return False


def get_frame(page, url_pattern: str, timeout_ms: int = PAGE_READY_TIMEOUT_MS):
    """按 URL 子串等待并返回目标 iframe（优先返回当前可见的那个）。

    HP 壳的 changeView 会保留其它模块（或同一 URL 用不同 nodeId 打开的）隐藏 iframe，
    只按 URL 取第一个会拿到隐藏的旧页面，导致后续“元素不可见”超时。
    """
    deadline = time.time() + timeout_ms / 1000
    pattern = url_pattern.split("?")[0]
    last_error: Exception | None = None
    fallback = None
    while time.time() < deadline:
        candidates = [f for f in page.frames
                      if pattern in f.url and not f.is_detached()]
        for frame in candidates:
            if _frame_visible(frame):
                try:
                    frame.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
                return frame
        if candidates and fallback is None:
            fallback = candidates[0]
        page.wait_for_timeout(200)
    if fallback is not None:
        return fallback  # 兜底：确实没有可见实例时仍返回已存在的 frame
    raise TimeoutError(f"未找到 iframe：{url_pattern}；当前 frames="
                       f"{[f.url for f in page.frames]}") from last_error


def open_module(page, url: str, title: str = "", node_id: str = "", timeout_ms: int = PAGE_READY_TIMEOUT_MS):
    """通过顶层 changeView(title, url, nodeId) 打开业务模块，返回 iframe（Frame）。

    比菜单点击稳定：不依赖菜单展开状态；nodeId 可传任意唯一串（仅用于 tab 标识）。
    同一个 nodeId 重复 changeView 时，外壳可能复用已有标签却不激活它（iframe 保持
    display:none），此时按 URL 取到的 frame 是隐藏的：Playwright 的 `:visible` 判定会失效
    （行定位找不到但 DOM 里明明有）。这里检测到隐藏后改用唯一 nodeId 再开一个可见标签。
    """
    node_id = node_id or ("smoke-" + re.sub(r"\W+", "-", url))
    page.evaluate(
        """([u, t, id]) => {
            if (typeof changeView !== 'function') throw new Error('changeView 不存在');
            changeView(t, u, id);
        }""",
        [url, title or url, node_id],
    )
    frame = get_frame(page, url, timeout_ms)
    if not _frame_visible(frame) or not content_ready(frame):
        # 同一 nodeId 复用旧标签未激活 / 模块文档被压成 0 宽时，换唯一 nodeId 新开一个可见标签
        unique = f"{node_id}-{int(time.time() * 1000)}"
        page.evaluate(
            """([u, t, id]) => {
                if (typeof changeView !== 'function') throw new Error('changeView 不存在');
                changeView(t, u, id);
            }""",
            [url, title or url, unique],
        )
        frame = get_frame(page, url, timeout_ms)
    return frame


def confirm_dialog(page, frame=None, button_text: str = "确定", timeout_ms: int = 15000) -> str:
    """点击 Layui 确认弹窗的确定按钮；top 优先，frame 兜底。

    返回 'top' 或 'frame'（便于排查）。
    """
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        top_ok = page.locator(".layui-layer-dialog .layui-layer-btn0")
        if top_ok.count() > 0:
            top_ok.last.click()
            return "top"
        if frame is not None:
            frame_ok = frame.locator(".layui-layer-dialog .layui-layer-btn0")
            if frame_ok.count() > 0:
                frame_ok.last.click()
                return "frame"
        page.wait_for_timeout(200)
    raise TimeoutError(f"未出现确认弹窗（按钮文案：{button_text}）")


def wait_for_msg(page, frame=None, timeout_ms: int = 8000) -> str:
    """等待 float msg 并返回文本；没有则返回空串。"""
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        loc = page.locator(".layui-layer-msg")
        if loc.count() > 0:
            return (loc.last.inner_text() or "").strip()
        if frame is not None:
            floc = frame.locator(".layui-layer-msg")
            if floc.count() > 0:
                return (floc.last.inner_text() or "").strip()
        page.wait_for_timeout(200)
    return ""


def close_all_layers(page) -> None:
    """关闭顶层所有 layer 弹窗并清理遗留遮罩（用例收尾/切换页面时清理遮挡）。"""
    try:
        page.evaluate(
            """() => {
                const docs = [];
                try { docs.push(window.document); } catch (e) {}
                try { if (window.top) docs.push(window.top.document); } catch (e) {}
                for (const doc of docs) {
                    try { doc.querySelectorAll('.layui-layer-shade').forEach(n => n.remove()); } catch (e) {}
                }
                try { if (window.top && window.top.layer) window.top.layer.closeAll(); } catch (e) {}
                try { if (window.layer) window.layer.closeAll(); } catch (e) {}
                for (const doc of docs) {
                    try { doc.querySelectorAll('.layui-layer-shade').forEach(n => n.remove()); } catch (e) {}
                    try { doc.body.style.overflow = ''; } catch (e) {}
                }
            }"""
        )
        page.wait_for_timeout(400)
    except Exception:  # noqa: BLE001 - 页面可能已关闭
        pass
