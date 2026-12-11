"""签名二维码解码：把页面上的 `data:image/png;base64,...` 二维码还原成扫码签名页 URL。

用途（2026-12-10 起审批签名必填）：审批办理弹窗不再给出 token 字段，只把
「扫码页 URL + token」编码进二维码图片；自动化用 cv2 解码后在新标签页打开扫码页，
用鼠标手写签名（等价于手机扫码），PC 端轮询自动回填。
"""
from __future__ import annotations

import base64

import cv2
import numpy as np


def decode_qr_data_url(data_url: str) -> str:
    """解码 data URL 形式的二维码图片，返回其中的文本（扫码页 URL）。"""
    payload = (data_url or "").strip()
    if not payload:
        raise ValueError("二维码图片为空")
    if payload.startswith("data:image"):
        if "," not in payload:
            raise ValueError("二维码 data URL 缺少 base64 内容")
        payload = payload.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload)
    except Exception as exc:  # noqa: BLE001 - 统一转成可读错误
        raise ValueError(f"二维码 base64 解码失败：{exc}") from exc
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("二维码图片无法解析（不是有效 PNG/JPEG）")
    text, _points, _straight = cv2.QRCodeDetector().detectAndDecode(image)
    text = (text or "").strip()
    if not text:
        raise ValueError("二维码图片里没有识别到文本")
    return text
