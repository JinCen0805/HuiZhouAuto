"""流程公共工具：轮询等待业务状态。"""
from __future__ import annotations

import time


def wait_until(predicate, timeout_s: float = 20.0, interval_s: float = 1.0,
               message: str = "等待超时", describe=None):
    """轮询直到 predicate 返回真值；超时抛 TimeoutError。

    describe：可选无参可调用对象，超时时再读一次现场（如当前状态文案），
    让报错带上「实际是什么」，而不是只有谓词返回的 None。
    """
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval_s)
    detail = ""
    if describe is not None:
        try:
            detail = f"；实际：{describe()!r}"
        except Exception as exc:  # noqa: BLE001 - 诊断读取失败不应掩盖原始超时
            detail = f"；实际状态读取失败：{exc}"
    raise TimeoutError(f"{message}（{timeout_s}s）；最后结果：{last!r}{detail}")
