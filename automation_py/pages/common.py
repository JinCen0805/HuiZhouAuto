"""通用表格/弹窗辅助：行定位、行内按钮点击。"""
from __future__ import annotations

import time

from core.browser import confirm_dialog  # noqa: F401  (re-export 便于页面类使用)

READY_TIMEOUT_MS = 20000
VISIBLE_VIEW = ".layui-table-view:visible"


def wait_table_rows(frame, timeout_ms: int = READY_TIMEOUT_MS) -> None:
    """等待“可见的”表格至少出现一行数据（页签切换后旧表格仍隐藏，不能只看 DOM 存在）。"""
    frame.wait_for_function(
        """() => Array.from(document.querySelectorAll('.layui-table-view'))
                 .some(t => t.offsetParent !== null && t.querySelector('tbody tr'))""",
        timeout=timeout_ms,
    )


def wait_table_settled(frame, timeout_ms: int = READY_TIMEOUT_MS, allow_empty: bool = True) -> None:
    """等待“可见的”表格渲染完成：有数据行，或（allow_empty 时）已出「暂无数据」。

    列表页在搜索无结果时会留下空表，「必须有行」的等待会让后续再搜（比如按申请单号续跑）
    直接超时；这里把“渲染完成”与“有数据”分开判定。
    """
    frame.wait_for_function(
        """(allowEmpty) => Array.from(document.querySelectorAll('.layui-table-view'))
             .some(t => {
                 if (t.offsetParent === null) return false;
                 if (t.querySelector('tbody tr')) return true;
                 return !!allowEmpty && !!t.querySelector('.layui-none');
             })""",
        arg=allow_empty,
        timeout=timeout_ms,
    )


def js_click(locator, timeout_ms: int = READY_TIMEOUT_MS) -> None:
    """用元素原生 click() 触发点击（绕过 Layui 固定列遮挡/滚动抖动导致的 actionability 超时）。

    Layui 表格的固定列在滚动或表格不溢出时会被隐藏，Playwright 的可点性检查会反复
    “element is not visible”；jQuery 的委托事件对原生 click() 同样生效，因此直接派发。
    """
    locator.first.wait_for(state="attached", timeout=timeout_ms)
    locator.first.evaluate("el => el.click()")


def confirm_or_msg(page, frame=None, timeout_ms: int = 10000) -> tuple[str, str]:
    """等待“确认框或提示”，二者出现其一即返回：('confirm', '') 或 ('msg', 文案)。

    用于区分“需要二次确认”和“被前端校验拦下并弹了 3 秒提示”两种情况。
    """
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        ok = page.locator(".layui-layer-dialog .layui-layer-btn0")
        if ok.count() > 0:
            ok.last.click()
            return "confirm", ""
        if frame is not None:
            fok = frame.locator(".layui-layer-dialog .layui-layer-btn0")
            if fok.count() > 0:
                fok.last.click()
                return "confirm", ""
        msg = page.locator(".layui-layer-msg")
        if msg.count() > 0:
            return "msg", (msg.last.inner_text() or "").strip()
        if frame is not None:
            fmsg = frame.locator(".layui-layer-msg")
            if fmsg.count() > 0:
                return "msg", (fmsg.last.inner_text() or "").strip()
        page.wait_for_timeout(200)
    return "", ""


def find_row_by_text(frame, text: str, timeout_ms: int = READY_TIMEOUT_MS):
    """按行文本查找表格行（返回 Locator，多匹配取第一个）。

    优先用 Playwright 的可见行定位；外壳偶尔会把模块文档的 body 布局压成 0 宽
    （`bodyW=0` 但 innerW 正常、DOM 与行文本都在），此时 `:visible` 永远不命中，
    退回按 DOM 打标记定位——后续点击用原生 click，不受零尺寸布局影响。
    """
    deadline = time.time() + timeout_ms / 1000
    rows = frame.locator(f"{VISIBLE_VIEW} tr", has_text=text)
    while time.time() < deadline:
        if rows.count() > 0:
            return rows.first
        frame.wait_for_timeout(200)
    try:
        found = frame.evaluate(
            """(t) => {
                const rows = Array.from(document.querySelectorAll('.layui-table-view tbody tr'));
                for (let i = 0; i < rows.length; i++) {
                    if ((rows[i].innerText || '').includes(t)) {
                        rows[i].setAttribute('data-auto-row', '1');
                        return true;
                    }
                }
                return false;
            }""", text)
        if found:
            return frame.locator('tr[data-auto-row="1"]').first
    except Exception:  # noqa: BLE001 - 兜底失败才报错
        pass
    # 失败诊断：表格数量/可见宽度/行文本，区分“表格不可见”和“行文本不匹配”
    try:
        stats = frame.evaluate(
            """() => {
                const views = Array.from(document.querySelectorAll('.layui-table-view'));
                return {
                    views: views.length,
                    visible: views.map(v => Math.round(v.getBoundingClientRect().width)),
                    bodyW: Math.round(document.body.getBoundingClientRect().width),
                    innerW: window.innerWidth,
                    visibility: document.visibilityState,
                    rows: Array.from(document.querySelectorAll('.layui-table-view tbody tr'))
                        .slice(0, 5).map(tr => (tr.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 90)),
                };
            }""")
    except Exception as exc:  # noqa: BLE001 - 诊断信息读不到不影响主流程
        stats = f"读取失败：{exc}"
    body = frame.locator("body").inner_text(timeout=5000)
    raise LookupError(
        f"未找到包含 {text!r} 的表格行；表格诊断={stats}；页面文本：{body[:400]!r}")


def click_row_event(page, frame, row_text: str, event: str) -> None:
    """点击某行内 `button[lay-event=event]`；优先点固定列中的可见按钮。

    外层布局异常（模块文档 body 宽 0）时 Playwright 的可点性检查会超时，
    退回原生 `el.click()`——jQuery 委托事件对原生 click 同样生效。
    """
    selector = f"button[lay-event='{event}']"
    fixed_button = frame.locator(
        f"{VISIBLE_VIEW} .layui-table-fixed tr", has_text=row_text
    ).locator(selector)
    if fixed_button.count() > 0:
        try:
            fixed_button.first.click(force=True, timeout=5000)
            return
        except Exception:  # noqa: BLE001 - 零尺寸布局下改用原生 click
            js_click(fixed_button.first)
            return
    row = find_row_by_text(frame, row_text)
    button = row.locator(selector)
    if button.count() > 0:
        try:
            button.first.click(force=True, timeout=5000)
        except Exception:  # noqa: BLE001 - 零尺寸布局下改用原生 click
            js_click(button.first)
        return
    raise LookupError(f"行 {row_text!r} 中未找到按钮 lay-event={event!r}")


def click_button_text(frame, text: str, timeout_ms: int = READY_TIMEOUT_MS) -> None:
    """按按钮文本点击（精确匹配优先）。"""
    locator = frame.locator("button", has_text=text)
    locator.first.wait_for(state="visible", timeout=timeout_ms)
    locator.first.click()


def page_has_text(frame, text: str, timeout_ms: int = 5000) -> bool:
    try:
        frame.locator("body", has_text=text).wait_for(timeout=timeout_ms)
        return True
    except Exception:  # noqa: BLE001
        return False
